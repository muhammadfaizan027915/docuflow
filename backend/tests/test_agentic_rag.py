"""Run from backend/: uv run python -m unittest discover tests"""

import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException, UploadFile
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, messages_from_dict
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import src.users.models  # noqa: F401
from src.api_keys.models import ApiKey
from src.chat.messages import ShownMessage
from src.chat.models import Conversation
from src.chat.pipeline import ChatRun
from src.chat.repository import ConversationRepository
from src.chat.schemas import HumanInput, RunOptions
from src.database import Base
from src.ingestion.pipeline import MAX_CHUNK_CHARS, DocumentFile
from src.knowledge_base.models import Document, KnowledgeBase, Namespace
from src.knowledge_base.service import KnowledgeBaseService
from src.rag.agent import MAX_SEARCHES


class FakeModel(BaseChatModel):
    """Plays back turns. A turn is text, a list of queries to search, or an error."""

    turns: list
    seen: list = []
    tools: list = []

    @property
    def _llm_type(self):
        return "fake"

    def bind_tools(self, tools, **kwargs):
        self.tools[:] = [t.name for t in tools]
        return self

    def _next(self, messages):
        self.seen.append(messages)
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        if isinstance(turn, str):
            return turn, []
        return "Let me look.", [
            {
                "name": "search_knowledge_base",
                "id": f"c{len(self.seen)}-{i}",
                "args": {"query": q, "reason": "why"},
            }
            for i, q in enumerate(turn)
        ]

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        text, calls = self._next(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(text, tool_calls=calls))])

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        text, calls = self._next(messages)
        for word in text.split(" "):
            if word == "BREAK":
                raise RuntimeError("busy")
            yield ChatGenerationChunk(message=AIMessageChunk(word + " "))
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                "",
                tool_call_chunks=[
                    {**c, "args": json.dumps(c["args"]), "index": i} for i, c in enumerate(calls)
                ],
            )
        )


def hit(id, part=1):
    return {
        "id": f"doc#{part}",
        "text": f"text of {id}",
        "metadata": {"source": "uploads/a.pdf", "part": part},
    }


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.db = Session(engine)
        self.addCleanup(self.db.close)
        self.conversation = Conversation(id=1, user_id=1)
        self.google_key = ApiKey(user_id=1, provider="google", key="k")
        self.db.add_all(
            [
                self.conversation,
                self.google_key,
                ApiKey(user_id=1, provider="pinecone", key="k"),
                KnowledgeBase(id=1, user_id=1),
                Namespace(id=7, kb_id=1, name="n", pinecone_ref="ns"),
            ]
        )
        self.db.commit()


class ChatTest(DatabaseTestCase):
    def ask(self, turns, search=None, content="q?"):
        """Return the page's messages at the end, all events, and the model."""
        model = FakeModel(turns=list(turns), seen=[], tools=[])
        options = RunOptions(model="m", provider="google", namespace_id=7 if search else None)
        with patch("src.chat.pipeline.Provider.chat_model", return_value=model):
            run = ChatRun(self.db, self.conversation, HumanMessage(content, id="h"), options)

        events = []
        with patch("src.rag.search_tool.PineconeVectorStore") as store:
            store.return_value.query.side_effect = lambda namespace, query: search(query)
            for block in run.stream():
                event, data = block.strip().split("\n")
                events.append((event[7:], json.loads(data[6:])))
        values = [d["messages"] for e, d in events if e == "values"]
        return values[-1], events, model

    def saved(self):
        rows = ConversationRepository(self.db).get_messages(1)
        return [message for row in rows for message in row.to_langchain()]

    def test_model_can_answer_without_searching(self):
        messages, events, model = self.ask(["Hello there"], lambda q: self.fail("searched"))
        self.assertEqual(model.tools, ["search_knowledge_base"])
        self.assertEqual([m["type"] for m in messages], ["human", "ai"])
        self.assertGreater(sum(e == "messages" for e, _ in events), 1)  # token by token

    def test_results_go_to_the_model_and_only_sources_to_the_page(self):
        results = {"one": [hit("a", 2)], "two": [hit("a", 2), hit("b", 1)]}
        messages, _, model = self.ask([["one"], ["two"], "Answer [1]"], results.get)
        # Numbered by discovery, shown in document order.
        self.assertEqual(
            model.seen[-1][-1].content,
            "[2] (a.pdf, part 1)\ntext of b\n\n[1] (a.pdf, part 2)\ntext of a",
        )
        self.assertEqual([m["type"] for m in messages], ["human", "ai", "tool", "ai", "tool", "ai"])
        self.assertEqual([s["n"] for s in messages[4]["artifact"]], [1, 2])
        self.assertEqual(
            [(s["id"], s["namespace_id"]) for s in messages[4]["artifact"]],
            [("doc#2", 7), ("doc#1", 7)],
        )
        self.assertEqual(messages[4]["content"], "")

    def test_saved_chat_looks_the_same_and_next_turn_gets_plain_history(self):
        shown, _, _ = self.ask([["one"], "Answer [1]"], lambda q: [hit("a")])
        saved = [ShownMessage(m).to_page() for m in self.saved()]
        for key in ("type", "tool_calls", "artifact"):
            self.assertEqual([m.get(key) for m in saved], [m.get(key) for m in shown])
        self.assertEqual(
            {r.namespace_id for r in ConversationRepository(self.db).get_messages(1)}, {7}
        )

        messages, _, model = self.ask(["Second"])
        self.assertEqual([m.type for m in model.seen[0]], ["system", "human", "ai", "human"])
        self.assertEqual(model.seen[0][2].content.strip(), "Answer [1]")
        self.assertEqual(model.tools, [])
        self.assertEqual(len(messages), len(saved) + 2)

    def test_searches_are_limited_and_the_model_still_answers(self):
        searched = []
        turns = [[str(i)] for i in range(MAX_SEARCHES + 1)] + ["Done"]
        messages, _, _ = self.ask(turns, lambda q: searched.append(q) or [])
        self.assertEqual(len(searched), MAX_SEARCHES)
        self.assertEqual(messages[-2]["status"], "error")
        self.assertEqual(messages[-1]["content"].strip(), "Done")

    def test_partial_answer_is_saved_on_error(self):
        _, events, _ = self.ask([["one"], "Half an BREAK answer"], lambda q: [])
        self.assertEqual(
            events[-1], ("error", {"error": "RuntimeError", "message": "LLM error: busy"})
        )
        self.assertEqual([m.type for m in self.saved()], ["human", "ai", "tool", "ai"])
        self.assertEqual(self.saved()[-1].text.strip(), "Half an")

    def test_failures_without_an_answer_are_reported_and_not_saved(self):
        def broken(q):
            raise RuntimeError("down")

        for turns, search, error in (
            ([["x"]], broken, "Knowledge base error: down"),
            ([RuntimeError("busy")], None, "LLM error: busy"),
            ([""], None, "LLM error: The model returned no answer. Please try again."),
        ):
            _, events, _ = self.ask(turns, search)
            self.assertEqual((events[-1][0], events[-1][1]["message"]), ("error", error))
            self.assertEqual(self.saved(), [])

    def test_blank_api_key_is_a_clear_error(self):
        self.google_key.key = ""
        options = RunOptions(model="m", provider="google")
        with self.assertRaises(HTTPException) as caught:
            ChatRun(self.db, self.conversation, HumanMessage("q?"), options)
        self.assertEqual(caught.exception.status_code, 400)

    def test_attached_file_reaches_the_model_only(self):
        image = {"type": "image", "base64": "aGk=", "mime_type": "image/png"}
        messages, _, model = self.ask(["ok"], content=[{"type": "text", "text": "see"}, image])
        self.assertEqual(model.seen[0][-1].content[1], image)
        self.assertEqual(messages[0]["content"], "see")
        self.assertEqual(self.saved()[0].content, "see")


class PassageTest(DatabaseTestCase):
    def test_only_the_owner_can_read_a_passage(self):
        with patch("src.knowledge_base.service.PineconeVectorStore") as store:
            store.return_value.get_text.side_effect = lambda namespace, id: (
                "full text" if (namespace, id) == ("ns", "doc#1") else None
            )
            self.assertEqual(KnowledgeBaseService(self.db, 1).get_passage(7, "doc#1"), "full text")
            for user_id, passage_id in ((2, "doc#1"), (1, "gone#1")):
                with self.assertRaises(HTTPException) as caught:
                    KnowledgeBaseService(self.db, user_id).get_passage(7, passage_id)
                self.assertEqual(caught.exception.status_code, 404)


class UploadTest(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.uploads = Path(folder.name) / "uploads"
        self.uploads.mkdir()
        for target, value in (
            ("UPLOAD_DIR", str(self.uploads)),
            ("PineconeVectorStore", MagicMock()),
        ):
            patcher = patch(f"src.knowledge_base.service.{target}", value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def upload(self, name, text):
        with patch.object(DocumentFile, "chunks", return_value=[{"text": text}]):
            file = UploadFile(io.BytesIO(text.encode()), filename=name)
            return KnowledgeBaseService(self.db, 1).upload_document(7, file)

    def test_same_name_keeps_both_files(self):
        self.upload("a.txt", "one")
        self.upload("a.txt", "two")
        paths = [Path(document.file_url) for document in self.db.query(Document)]
        self.assertEqual([path.read_text() for path in paths], ["one", "two"])
        self.assertEqual({path.name for path in paths}, {"a.txt"})  # Shown in citations.

    def test_a_path_as_name_stays_inside_uploads(self):
        for name in ("../../evil.txt", "/tmp/evil.txt", "..\\..\\evil.txt"):
            self.assertEqual(self.upload(name, "x")["filename"], "evil.txt")
        for document in self.db.query(Document):
            self.assertIn(self.uploads, Path(document.file_url).resolve().parents)
        self.assertEqual(list(self.uploads.parent.iterdir()), [self.uploads])

    def test_failed_upload_leaves_no_file(self):
        with patch.object(DocumentFile, "to_records", side_effect=RuntimeError("bad file")):
            with self.assertRaises(HTTPException):
                self.upload("a.txt", "one")
        self.assertEqual(list(self.uploads.iterdir()), [])


class HumanInputTest(unittest.TestCase):
    def test_text_files_become_text_and_the_typed_text_comes_first(self):
        file = {"type": "file", "base64": "aGk=", "mime_type": "text/plain"}
        message = HumanInput(type="human", id="h", content=[file]).to_langchain()
        self.assertEqual(
            [b["text"] for b in message.content], ["", "<attached_file>\nhi\n</attached_file>"]
        )


class StepsMigrationTest(unittest.TestCase):
    def test_old_steps_become_langchain_messages(self):
        path = next(Path("alembic/versions").glob("c5b8e0f4a721_*.py"))
        spec = importlib.util.spec_from_file_location("migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        source = {"n": 1, "source": "a.pdf", "snippet": "s"}
        messages = messages_from_dict(
            migration.to_langchain(
                5,
                "Answer",
                [
                    {"id": 1, "kind": "plan", "label": "Planning", "detail": "need it"},
                    {"id": 2, "kind": "search", "label": "Searching: x", "sources": [source]},
                    {"id": 3, "kind": "answer", "label": "Writing the answer"},
                ],
            )
        )
        self.assertEqual([m.type for m in messages], ["ai", "tool", "ai"])
        self.assertEqual(messages[0].content[0]["reasoning"], "need it")
        self.assertEqual(messages[0].tool_calls[0]["args"]["query"], "x")
        self.assertEqual(messages[1].artifact, [source])
        self.assertEqual(messages[2].text, "Answer")


class MergeChunksTest(unittest.TestCase):
    def test_joins_small_keeps_order_and_limit(self):
        self.assertEqual(
            DocumentFile.merge(["Module 1", " ", "14 topics"]), ["Module 1\n\n14 topics"]
        )
        big = "x" * (MAX_CHUNK_CHARS - 5)
        self.assertEqual(
            DocumentFile.merge([big, "tail of doc", "end"]), [big, "tail of doc\n\nend"]
        )


class LoadChunksTest(unittest.TestCase):
    def test_pdf_text_is_chunked_per_page_with_page_numbers(self):
        long_page = "\n".join(f"line {i} " + "x" * 90 for i in range(30))
        with patch.object(DocumentFile, "_pdf_pages", return_value=["Module 1", "", long_page]):
            chunks = DocumentFile("a.pdf", "pdf").chunks()
        self.assertEqual(chunks[0], {"text": "Module 1", "page": 1})
        self.assertEqual({c["page"] for c in chunks[1:]}, {3})
        self.assertGreater(len(chunks), 2)
        self.assertEqual("\n".join(c["text"] for c in chunks[1:]), long_page)


if __name__ == "__main__":
    unittest.main()
