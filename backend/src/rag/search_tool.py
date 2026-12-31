import os
from threading import Lock
from typing import Dict, List, Literal, Tuple, Type

from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field, PrivateAttr

from src.vectorstore.pinecone import PineconeVectorStore


class KnowledgeBaseError(Exception):
    pass


class SearchInput(BaseModel):
    """What the model fills in when it calls the tool."""

    query: str = Field(description="A specific, self-contained phrase to look for.")
    reason: str = Field(description="One short sentence for the user: what you still need and why.")


class KnowledgeBaseSearchTool(BaseTool):
    """The model calls this by itself when it needs the user's documents.

    Make a new one for each run: passages keep one citation number across its calls.
    """

    name: str = "search_knowledge_base"
    description: str = (
        "Semantic search over the user's uploaded documents. "
        "Returns numbered passages with their file, page and part."
    )
    args_schema: Type[BaseModel] = SearchInput
    response_format: Literal["content", "content_and_artifact"] = "content_and_artifact"

    pinecone_key: str = Field(repr=False)
    pinecone_ref: str
    namespace_id: int

    _numbers: Dict[str, int] = PrivateAttr(default_factory=dict)
    _lock: Lock = PrivateAttr(default_factory=Lock)  # Calls made together run in threads.

    def _run(self, query: str, reason: str) -> Tuple[str, List[Dict]]:
        try:
            hits = PineconeVectorStore(self.pinecone_key).query(self.pinecone_ref, query)
        except Exception as e:
            raise KnowledgeBaseError(f"Knowledge base error: {e}") from e

        self._number(hits)

        return self._text_for_model(hits), self._sources_for_page(hits)

    def _number(self, hits: List[Dict]) -> None:
        with self._lock:
            for hit in hits:
                self._numbers.setdefault(hit["id"], len(self._numbers) + 1)

    def _text_for_model(self, hits: List[Dict]) -> str:
        """In document order, so a section cut across chunks reads as one text again."""
        ordered = sorted(
            hits, key=lambda hit: (hit["id"].rpartition("#")[0], hit["metadata"].get("part", 0))
        )
        passages = [
            f"[{self._numbers[hit['id']]}] ({self._source_label(hit['metadata'])}, "
            f"part {hit['metadata'].get('part', 0)})\n{hit['text']}"
            for hit in ordered
        ]

        return "\n\n".join(passages) or "(nothing found)"

    def _sources_for_page(self, hits: List[Dict]) -> List[Dict]:
        """Best hit first. The page loads the full text by id when the user opens a source."""
        return [
            {
                "n": self._numbers[hit["id"]],
                "id": hit["id"],
                "namespace_id": self.namespace_id,
                "source": self._source_label(hit["metadata"]),
                "snippet": hit["text"][:200],
            }
            for hit in hits
        ]

    @staticmethod
    def _source_label(metadata: Dict) -> str:
        name = os.path.basename(metadata.get("source", ""))
        return f"{name}, page {metadata['page']}" if "page" in metadata else name
