from typing import List

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.auth.deps import get_current_user
from src.chat.attachments import Attachment
from src.chat.deps import get_conversation
from src.chat.models import Conversation
from src.chat.pipeline import ChatRun
from src.chat.schemas import ConversationCreate, ConversationResponse, MessagesResponse, RunRequest
from src.chat.service import ConversationService
from src.database import get_db
from src.users.models import User

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("", response_model=ConversationResponse)
def create_conversation(
    data: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ConversationService(db, current_user.id).create_conversation(data.title)


@router.get("", response_model=List[ConversationResponse])
def get_conversations(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return ConversationService(db, current_user.id).get_conversations()


@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ConversationService(db, current_user.id).delete_conversation(conversation_id)
    return {"message": "Conversation deleted"}


@router.get("/{conversation_id}/messages", response_model=MessagesResponse)
def get_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ConversationService(db, current_user.id).get_messages(conversation_id)


@router.post("/{conversation_id}/chat/stream")
def chat_stream(
    data: RunRequest,
    conversation: Conversation = Depends(get_conversation),
    db: Session = Depends(get_db),
):
    message = data.input.messages[0].to_langchain()
    run = ChatRun(db, conversation, message, data.config.configurable)

    return StreamingResponse(
        run.stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{conversation_id}/upload", dependencies=[Depends(get_conversation)])
def upload_file(file: UploadFile = File(...)):
    return Attachment(file).to_page()
