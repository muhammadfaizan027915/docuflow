from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.api_keys.models import ApiKey
from src.api_keys.repository import ApiKeyRepository
from src.providers.factory import PROVIDERS


class ApiKeyService:
    """One user's provider keys."""

    def __init__(self, db: Session, user_id: int):
        self.repository = ApiKeyRepository(db)
        self.user_id = user_id

    def add_key(self, provider: str, key: str) -> None:
        self.repository.create(self.user_id, provider, key)

    def get_keys(self) -> List[ApiKey]:
        return self.repository.get_all(self.user_id)

    def get_key(self, key_id: int) -> ApiKey:
        api_key = self.repository.get_by_id(self.user_id, key_id)
        if not api_key:
            raise HTTPException(status_code=404, detail="API key not found")

        return api_key

    def delete_key(self, key_id: int) -> None:
        self.repository.delete(self.get_key(key_id))

    def get_models(self, key_id: int) -> List[Dict[str, str]]:
        """The chat models this key can be used for."""
        api_key = self.get_key(key_id)
        provider = PROVIDERS.get(api_key.provider)
        if not provider:
            raise HTTPException(status_code=400, detail=f"Unknown provider: {api_key.provider}")

        return [{"id": id, **info} for id, info in provider.models.items()]

    def find_secret(self, provider: str) -> Optional[str]:
        api_key = self.repository.get_by_provider(self.user_id, provider)
        return api_key.key if api_key else None

    def require_secret(self, provider: str) -> str:
        """The key itself, or a 400 that tells the user to add one."""
        secret = self.find_secret(provider)
        if secret is None:
            raise HTTPException(
                status_code=400,
                detail=f"No {provider.capitalize()} API key found. Add one in Settings first.",
            )

        return secret
