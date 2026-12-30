from typing import List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.chat.messages import ShownMessage
from src.chat.models import Conversation
from src.chat.repository import ConversationRepository
from src.chat.schemas import MessagesResponse


class ConversationService:
    """One user's chats."""

    def __init__(self, db: Session, user_id: int):
        self.repository = ConversationRepository(db)
        self.user_id = user_id

    def create_conversation(self, title: str) -> Conversation:
        return self.repository.create(self.user_id, title)

    def get_conversations(self) -> List[Conversation]:
        return self.repository.get_all(self.user_id)

    def get_conversation(self, conversation_id: int) -> Conversation:
        conversation = self.repository.get_by_id(self.user_id, conversation_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")

        return conversation

    def delete_conversation(self, conversation_id: int) -> None:
        self.repository.delete(self.get_conversation(conversation_id))

    def get_messages(self, conversation_id: int) -> MessagesResponse:
        conversation = self.get_conversation(conversation_id)
        rows = self.repository.get_messages(conversation.id)

        return MessagesResponse(
            messages=[
                ShownMessage(message).to_page() for row in rows for message in row.to_langchain()
            ],
            # The page picks the last used knowledge base again after a reload.
            namespace_id=rows[-1].namespace_id if rows else None,
        )
