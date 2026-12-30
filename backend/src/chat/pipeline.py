import json
from typing import Any, Iterator, List, Optional

from fastapi import HTTPException
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    messages_to_dict,
)
from sqlalchemy.orm import Session

from src.api_keys.service import ApiKeyService
from src.chat.messages import ShownMessage
from src.chat.models import Conversation
from src.chat.repository import ConversationRepository
from src.chat.schemas import RunOptions
from src.knowledge_base.service import KnowledgeBaseService
from src.providers.factory import Provider
from src.rag.agent import ChatAgent, DocumentAgent
from src.rag.search_tool import KnowledgeBaseError


class ChatRun:
    """One chat message: pick the agent, run it, stream its steps, save the exchange."""

    def __init__(
        self, db: Session, conversation: Conversation, message: HumanMessage, options: RunOptions
    ):
        self.db = db
        self.conversations = ConversationRepository(db)
        self.conversation_id = conversation.id
        self.user_id = conversation.user_id
        self.message = message
        self.options = options
        self.agent = self._pick_agent()
        self.new_messages: List[BaseMessage] = []  # What the agent added in this run.
        self.partial: Optional[AIMessageChunk] = None  # The model message being streamed now.

    def stream(self) -> Iterator[str]:
        """Server-sent events in the format LangChain's useStream() reads."""
        # Headers are already sent once streaming starts, so an error can't become an
        # HTTPException anymore. It has to travel as an event.
        try:
            yield from self._run_agent()
        except KnowledgeBaseError as e:
            yield self._event("error", {"error": "KnowledgeBaseError", "message": str(e)})
        except Exception as e:
            yield self._event("error", {"error": type(e).__name__, "message": f"LLM error: {e}"})

    def _pick_agent(self) -> ChatAgent:
        """One that can search the chosen knowledge base, or a plain one if none is chosen."""
        api_keys = ApiKeyService(self.db, self.user_id)
        api_key = api_keys.require_secret(self.options.provider)
        try:
            model = Provider.find(self.options.provider).chat_model(self.options.model, api_key)
        except Exception as e:  # A blank key, for example.
            raise HTTPException(status_code=400, detail=f"LLM error: {e}")

        if not self.options.namespace_id:
            return ChatAgent(model)

        namespace = KnowledgeBaseService(self.db, self.user_id).get_namespace(
            self.options.namespace_id
        )
        pinecone_key = api_keys.require_secret("pinecone")

        return DocumentAgent(model, pinecone_key, namespace)

    def _run_agent(self) -> Iterator[str]:
        messages = [*self._history(), self.message]
        sent = len(messages)
        try:
            for mode, data in self.agent.stream(messages):
                if mode == "values":
                    messages = data["messages"]
                    self.new_messages = messages[sent:]
                    shown = [ShownMessage(message).to_page() for message in messages]
                    yield self._event("values", {"messages": shown})
                else:
                    chunk, metadata = data
                    self._add_to_partial(chunk)
                    yield self._event("messages", [ShownMessage(chunk).to_page(), metadata])

            if not messages[-1].text.strip():
                raise RuntimeError("The model returned no answer. Please try again.")
        finally:
            # Also after an error or when the user leaves: a partial answer is already paid for.
            self._save()

    def _history(self) -> List[BaseMessage]:
        rows = self.conversations.get_messages(self.conversation_id)
        return [message for row in rows for message in row.to_langchain()]

    def _add_to_partial(self, chunk: BaseMessage) -> None:
        if not isinstance(chunk, AIMessageChunk):
            return

        same_message = self.partial is not None and self.partial.id == chunk.id
        self.partial = self.partial + chunk if same_message else chunk

    def _save(self) -> None:
        run = self._messages_to_save()
        if not run or not isinstance(run[-1], AIMessage):
            return

        answer = run[-1]
        if answer.tool_calls or not answer.text.strip():
            return

        self.conversations.save_messages(
            self.conversation_id,
            user_message=ShownMessage(self.message).typed_text(),
            assistant_response=answer.text,
            model=self.options.model,
            steps=messages_to_dict([ShownMessage(message).without_bulk() for message in run]),
            namespace_id=self.options.namespace_id,
        )

    def _messages_to_save(self) -> List[BaseMessage]:
        """This run's messages, plus the text that was cut off if the run broke."""
        partial = self.partial
        finished = {message.id for message in self.new_messages}
        if not partial or partial.tool_call_chunks or partial.id in finished:
            return self.new_messages

        return [*self.new_messages, AIMessage(partial.text, id=partial.id)]

    @staticmethod
    def _event(name: str, data: Any) -> str:
        return f"event: {name}\ndata: {json.dumps(data, default=str)}\n\n"
