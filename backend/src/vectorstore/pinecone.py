import ast
from typing import Dict, List, Optional

from pinecone import NotFoundError, Pinecone

from src.config import settings

TEXT_FIELD = "page_content"
EMBED_MODEL = "multilingual-e5-large"


class PineconeVectorStore:
    def __init__(self, api_key: str):
        pc = Pinecone(api_key=api_key)
        index_name = settings.PINECONE_INDEX_NAME
        try:
            self.index = pc.index(name=index_name)
        except NotFoundError:
            pc.indexes.create(
                name=index_name,
                schema={
                    "fields": {
                        TEXT_FIELD: {
                            "type": "string",
                            "embed": {"model": EMBED_MODEL, "metric": "cosine"},
                        }
                    }
                },
                timeout=120,
            )
            self.index = pc.index(name=index_name)

    def create_namespace(self, namespace: str) -> None:
        self.index.namespaces.create(name=namespace)

    def upsert(self, namespace: str, documents: List[Dict]) -> None:
        result = self.index.documents.batch_upsert(
            namespace=namespace,
            documents=[
                {
                    "_id": doc["id"],
                    TEXT_FIELD: doc["text"],
                    "metadata": str(doc.get("metadata", {})),
                }
                for doc in documents
            ],
            show_progress=False,
        )
        # batch_upsert reports failed batches in the result instead of raising.
        if result.failed_item_count:
            reason = result.errors[0].error_message if result.errors else "timed out"
            raise RuntimeError(
                f"{result.failed_item_count} of {result.total_item_count} "
                f"chunks were not stored: {reason}"
            )

    def query(self, namespace: str, query: str, top_k: int = 5) -> List[Dict]:
        results = self.index.documents.search(
            namespace=namespace,
            top_k=top_k,
            score_by=[{"type": "embed", "field": TEXT_FIELD, "query": query}],
            include_fields=[TEXT_FIELD, "metadata"],
        )
        hits = [self._to_result(match) for match in results.matches]
        return self._add_neighbours(namespace, hits)

    def get_text(self, namespace: str, id: str) -> Optional[str]:
        documents = self.index.documents.fetch(
            namespace=namespace, ids=[id], include_fields=[TEXT_FIELD]
        ).documents
        return documents[id].get(TEXT_FIELD) if id in documents else None

    @staticmethod
    def _to_result(document) -> Dict:
        return {
            "id": document.id,
            "text": document.get(TEXT_FIELD, ""),
            # Stored as str(dict) by upsert.
            "metadata": ast.literal_eval(document.get("metadata") or "{}"),
        }

    def _add_neighbours(self, namespace: str, hits: List[Dict]) -> List[Dict]:
        """Put the chunk before each hit and the two after it next to it, because
        a section usually runs on past the chunk that matched its heading."""
        wanted = {}
        for hit in hits:
            document_id, _, position = hit["id"].rpartition("#")
            if document_id:  # Chunks stored before ids had positions have none.
                n = int(position)
                wanted[hit["id"]] = [f"{document_id}#{n + i}" for i in (-1, 1, 2)]

        if not wanted:
            return hits

        ids = sorted({id for ids in wanted.values() for id in ids})
        fetched = self.index.documents.fetch(
            namespace=namespace, ids=ids, include_fields=[TEXT_FIELD, "metadata"]
        ).documents

        ordered = {}
        for hit in hits:
            ordered.setdefault(hit["id"], hit)
            for id in wanted.get(hit["id"], []):
                if id in fetched:
                    ordered.setdefault(id, self._to_result(fetched[id]))

        return list(ordered.values())

    def delete_namespace(self, namespace: str) -> None:
        try:
            self.index.namespaces.delete(name=namespace)
        except NotFoundError:
            pass  # Never created in Pinecone, or already gone.
