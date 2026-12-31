from typing import List

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from src.auth.deps import get_current_user
from src.database import get_db
from src.knowledge_base.schemas import (
    KnowledgeBaseResponse,
    NamespaceCreate,
    NamespaceResponse,
    PassageResponse,
)
from src.knowledge_base.service import KnowledgeBaseService
from src.users.models import User

router = APIRouter(prefix="/kb", tags=["knowledge-base"])


@router.get("", response_model=KnowledgeBaseResponse)
def get_kb(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return KnowledgeBaseService(db, current_user.id).get_kb()


@router.post("/namespaces", response_model=NamespaceResponse)
def create_namespace(
    data: NamespaceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return KnowledgeBaseService(db, current_user.id).create_namespace(data.name)


@router.get("/namespaces", response_model=List[NamespaceResponse])
def get_namespaces(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return KnowledgeBaseService(db, current_user.id).get_namespaces()


@router.delete("/namespaces/{namespace_id}")
def delete_namespace(
    namespace_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    KnowledgeBaseService(db, current_user.id).delete_namespace(namespace_id)
    return {"message": "Namespace deleted"}


@router.get("/namespaces/{namespace_id}/documents")
def get_documents(
    namespace_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return KnowledgeBaseService(db, current_user.id).get_namespace(namespace_id).documents


@router.get("/namespaces/{namespace_id}/passages/{passage_id}", response_model=PassageResponse)
def get_passage(
    namespace_id: int,
    passage_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return {"text": KnowledgeBaseService(db, current_user.id).get_passage(namespace_id, passage_id)}


@router.post("/namespaces/{namespace_id}/upload")
def upload_document(
    namespace_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return KnowledgeBaseService(db, current_user.id).upload_document(namespace_id, file)
