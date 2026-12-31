import os
import re
import shutil
import uuid
from typing import List

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from src.api_keys.service import ApiKeyService
from src.ingestion.pipeline import DocumentFile
from src.knowledge_base.models import KnowledgeBase, Namespace
from src.knowledge_base.repository import KnowledgeBaseRepository
from src.vectorstore.pinecone import PineconeVectorStore

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
ALLOWED_TYPES = ["pdf", "txt", "csv", "json"]


class KnowledgeBaseService:
    """One user's namespaces and documents, in the database and in Pinecone."""

    def __init__(self, db: Session, user_id: int):
        self.repository = KnowledgeBaseRepository(db)
        self.api_keys = ApiKeyService(db, user_id)
        self.user_id = user_id

    def get_kb(self) -> KnowledgeBase:
        return self.repository.get_or_create_kb(self.user_id)

    def get_namespaces(self) -> List[Namespace]:
        return self.repository.get_namespaces(self.get_kb().id)

    def get_namespace(self, namespace_id: int) -> Namespace:
        namespace = self.repository.get_namespace(self.user_id, namespace_id)
        if not namespace:
            raise HTTPException(status_code=404, detail="Namespace not found")

        return namespace

    def create_namespace(self, name: str) -> Namespace:
        pinecone_key = self.api_keys.require_secret("pinecone")
        pinecone_ref = self._new_pinecone_ref(name)
        try:
            PineconeVectorStore(pinecone_key).create_namespace(pinecone_ref)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Pinecone error: {e}")

        return self.repository.create_namespace(self.get_kb().id, name, pinecone_ref)

    def delete_namespace(self, namespace_id: int) -> None:
        namespace = self.get_namespace(namespace_id)

        # Without a key there is no way to reach Pinecone, so only the local row goes.
        pinecone_key = self.api_keys.find_secret("pinecone")
        if pinecone_key is not None:
            try:
                PineconeVectorStore(pinecone_key).delete_namespace(namespace.pinecone_ref)
            except Exception as e:
                raise HTTPException(status_code=502, detail=f"Pinecone error: {e}")

        self.repository.delete_namespace(namespace)

    def get_passage(self, namespace_id: int, passage_id: str) -> str:
        """The full text of one passage a chat answer cites."""
        namespace = self.get_namespace(namespace_id)
        pinecone_key = self.api_keys.require_secret("pinecone")
        try:
            text = PineconeVectorStore(pinecone_key).get_text(namespace.pinecone_ref, passage_id)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Pinecone error: {e}")

        if text is None:
            raise HTTPException(status_code=404, detail="Passage not found")

        return text

    def upload_document(self, namespace_id: int, file: UploadFile) -> dict:
        pinecone_ref = self.get_namespace(namespace_id).pinecone_ref

        # Browsers send only a name, but anyone can send a path like "../../x.pdf".
        filename = os.path.basename(file.filename.replace("\\", "/"))
        file_type = filename.split(".")[-1].lower()
        if file_type not in ALLOWED_TYPES:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {file_type}")

        pinecone_key = self.api_keys.require_secret("pinecone")
        file_path = self._save_to_disk(file, filename)

        try:
            store = PineconeVectorStore(pinecone_key)
            chunks = DocumentFile(file_path, file_type).to_records()
            store.upsert(pinecone_ref, chunks)
        except Exception as e:
            shutil.rmtree(os.path.dirname(file_path))
            raise HTTPException(status_code=500, detail=f"Ingestion error: {e}")

        # Ingestion can take minutes. SQLite reuses ids, so compare the ref as well.
        namespace = self.repository.get_namespace_fresh(self.user_id, namespace_id)
        if not namespace or namespace.pinecone_ref != pinecone_ref:
            shutil.rmtree(os.path.dirname(file_path))
            store.delete_namespace(pinecone_ref)
            raise HTTPException(status_code=409, detail="Namespace was deleted during the upload")

        document = self.repository.create_document(namespace_id, filename, file_type, file_path)

        return {
            "message": "Document uploaded and ingested",
            "filename": filename,
            "chunks": len(chunks),
            "document_id": document.id,
        }

    @staticmethod
    def _new_pinecone_ref(name: str) -> str:
        """Readable in the Pinecone console; the suffix keeps it unique across users."""
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "namespace"
        return f"{slug}-{uuid.uuid4().hex[:16]}"

    @staticmethod
    def _save_to_disk(file: UploadFile, filename: str) -> str:
        """In a folder of its own, so files with the same name don't overwrite each other."""
        folder = f"{UPLOAD_DIR}/{uuid.uuid4().hex}"
        os.makedirs(folder)
        file_path = f"{folder}/{filename}"
        with open(file_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        return file_path
