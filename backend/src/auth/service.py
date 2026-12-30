from fastapi import HTTPException
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from src.auth.repository import UserRepository
from src.auth.schemas import LoginRequest, RegisterRequest, TokenResponse
from src.core.security import AccessToken
from src.users.models import User


class AuthService:
    passwords = CryptContext(schemes=["bcrypt"], deprecated="auto")

    def __init__(self, db: Session):
        self.users = UserRepository(db)

    def register(self, data: RegisterRequest) -> User:
        if self.users.get_by_email(data.email):
            raise HTTPException(status_code=400, detail="Email already registered")

        return self.users.create(data.name, data.email, self.passwords.hash(data.password))

    def login(self, data: LoginRequest) -> TokenResponse:
        user = self.users.get_by_email(data.email)
        if not user or not self.passwords.verify(data.password, user.password):
            raise HTTPException(status_code=400, detail="Invalid email or password")

        return TokenResponse(access_token=AccessToken(user.email).encode())

    def get_user(self, token: str) -> User:
        """The user a login token belongs to."""
        try:
            email = AccessToken.decode(token).email
        except ValueError:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        user = self.users.get_by_email(email)
        if not user:
            raise HTTPException(status_code=401, detail="User not found")

        return user
