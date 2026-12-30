from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from src.config import settings


class AccessToken:
    """A login token. It says whose it is, and it expires."""

    def __init__(self, email: str):
        self.email = email

    def encode(self) -> str:
        lifetime = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        payload = {"sub": self.email, "exp": datetime.now(timezone.utc) + lifetime}

        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    @classmethod
    def decode(cls, token: str) -> "AccessToken":
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        except JWTError:
            raise ValueError("Invalid token")

        if payload.get("sub") is None:
            raise ValueError("Invalid token")

        return cls(payload["sub"])
