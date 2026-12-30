from fastapi import Depends
from sqlalchemy.orm import Session

from src.auth.deps import get_current_user
from src.chat.models import Conversation
from src.chat.service import ConversationService
from src.database import get_db
from src.users.models import User


def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Conversation:
    """The conversation in the URL, or 404 if this user has no such one."""
    return ConversationService(db, current_user.id).get_conversation(conversation_id)
