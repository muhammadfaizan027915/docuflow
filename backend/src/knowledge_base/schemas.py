from datetime import datetime
from typing import List

from pydantic import BaseModel


class NamespaceCreate(BaseModel):
    name: str


class NamespaceResponse(BaseModel):
    id: int
    name: str
    pinecone_ref: str
    created_at: datetime

    class Config:
        from_attributes = True


class PassageResponse(BaseModel):
    text: str


class KnowledgeBaseResponse(BaseModel):
    id: int
    created_at: datetime
    namespaces: List[NamespaceResponse] = []

    class Config:
        from_attributes = True
