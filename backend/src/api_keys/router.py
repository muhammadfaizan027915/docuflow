from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.api_keys.schemas import ApiKeyCreate, ApiKeyResponse, ModelResponse
from src.api_keys.service import ApiKeyService
from src.auth.deps import get_current_user
from src.database import get_db
from src.users.models import User

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


@router.post("")
def add_api_key(
    data: ApiKeyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ApiKeyService(db, current_user.id).add_key(data.provider, data.key)
    return {"message": "API key added"}


@router.get("", response_model=list[ApiKeyResponse])
def get_api_keys(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return ApiKeyService(db, current_user.id).get_keys()


@router.get("/{key_id}/models", response_model=list[ModelResponse])
def get_models(
    key_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return ApiKeyService(db, current_user.id).get_models(key_id)


@router.delete("/{key_id}")
def delete_api_key(
    key_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    ApiKeyService(db, current_user.id).delete_key(key_id)
    return {"message": "API key deleted"}
