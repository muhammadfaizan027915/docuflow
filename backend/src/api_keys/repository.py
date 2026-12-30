from typing import List, Optional

from sqlalchemy.orm import Session

from src.api_keys.models import ApiKey


class ApiKeyRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_provider(self, user_id: int, provider: str) -> Optional[ApiKey]:
        return (
            self.db.query(ApiKey)
            .filter(ApiKey.user_id == user_id, ApiKey.provider == provider)
            .first()
        )

    def get_by_id(self, user_id: int, key_id: int) -> Optional[ApiKey]:
        return self.db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.user_id == user_id).first()

    def get_all(self, user_id: int) -> List[ApiKey]:
        return self.db.query(ApiKey).filter(ApiKey.user_id == user_id).all()

    def create(self, user_id: int, provider: str, key: str) -> None:
        self.db.add(ApiKey(user_id=user_id, provider=provider, key=key))
        self.db.commit()

    def delete(self, api_key: ApiKey) -> None:
        self.db.delete(api_key)
        self.db.commit()
