from typing import List, Optional

from sqlalchemy.orm import Session

from src.chat.models import Message
from src.knowledge_base.models import Document, KnowledgeBase, Namespace


class KnowledgeBaseRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_or_create_kb(self, user_id: int) -> KnowledgeBase:
        kb = self.db.query(KnowledgeBase).filter(KnowledgeBase.user_id == user_id).first()
        if not kb:
            kb = KnowledgeBase(user_id=user_id)
            self._save(kb)

        return kb

    def create_namespace(self, kb_id: int, name: str, pinecone_ref: str) -> Namespace:
        namespace = Namespace(kb_id=kb_id, name=name, pinecone_ref=pinecone_ref)
        self._save(namespace)

        return namespace

    def get_namespaces(self, kb_id: int) -> List[Namespace]:
        return self.db.query(Namespace).filter(Namespace.kb_id == kb_id).all()

    def get_namespace(self, user_id: int, namespace_id: int) -> Optional[Namespace]:
        return (
            self.db.query(Namespace)
            .join(KnowledgeBase)
            .filter(Namespace.id == namespace_id, KnowledgeBase.user_id == user_id)
            .first()
        )

    def get_namespace_fresh(self, user_id: int, namespace_id: int) -> Optional[Namespace]:
        """As it is in the database now, not as this session last saw it."""
        self.db.expire_all()
        return self.get_namespace(user_id, namespace_id)

    def delete_namespace(self, namespace: Namespace) -> None:
        # Chats that used it stay, without the link.
        self.db.query(Message).filter(Message.namespace_id == namespace.id).update(
            {"namespace_id": None}
        )
        self.db.delete(namespace)
        self.db.commit()

    def create_document(
        self, namespace_id: int, filename: str, file_type: str, file_url: str
    ) -> Document:
        document = Document(
            namespace_id=namespace_id, filename=filename, file_type=file_type, file_url=file_url
        )
        self._save(document)

        return document

    def _save(self, row) -> None:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
