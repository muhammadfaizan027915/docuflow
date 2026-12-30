from typing import List, Optional

from sqlalchemy.orm import Session

from src.chat.models import Conversation, Message


class ConversationRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, user_id: int, title: str) -> Conversation:
        conversation = Conversation(user_id=user_id, title=title)
        self.db.add(conversation)
        self.db.commit()
        self.db.refresh(conversation)

        return conversation

    def get_all(self, user_id: int) -> List[Conversation]:
        return self.db.query(Conversation).filter(Conversation.user_id == user_id).all()

    def get_by_id(self, user_id: int, conversation_id: int) -> Optional[Conversation]:
        return (
            self.db.query(Conversation)
            .filter(Conversation.id == conversation_id, Conversation.user_id == user_id)
            .first()
        )

    def delete(self, conversation: Conversation) -> None:
        self.db.delete(conversation)
        self.db.commit()

    def get_messages(self, conversation_id: int) -> List[Message]:
        return (
            self.db.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .order_by(Message.id)
            .all()
        )

    def save_messages(
        self,
        conversation_id: int,
        user_message: str,
        assistant_response: str,
        model: str,
        steps: list,
        namespace_id: Optional[int] = None,
    ) -> None:
        shared = {
            "conversation_id": conversation_id,
            "model": model,
            "namespace_id": namespace_id,
        }
        self.db.add(Message(role="user", content=user_message, **shared))
        self.db.flush()  # Messages are read back in id order.
        self.db.add(Message(role="assistant", content=assistant_response, steps=steps, **shared))
        self.db.commit()
