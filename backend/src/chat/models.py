from typing import List

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, messages_from_dict
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from src.database import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    model = Column(String, nullable=True)
    # On assistant rows: every LangChain message of the run (tool calls, results,
    # answer), as messages_to_dict() gives them.
    steps = Column(JSON, nullable=True)
    namespace_id = Column(Integer, ForeignKey("namespaces.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    conversation = relationship("Conversation", back_populates="messages")

    def to_langchain(self) -> List[BaseMessage]:
        if self.steps:
            return messages_from_dict(self.steps)

        kind = HumanMessage if self.role == "user" else AIMessage

        return [kind(self.content, id=f"row-{self.id}")]
