from pydantic import BaseModel


class ApiKeyCreate(BaseModel):
    provider: str
    key: str


class ApiKeyResponse(BaseModel):
    id: int
    provider: str

    class Config:
        from_attributes = True


class ModelResponse(BaseModel):
    id: str
    display_name: str
    description: str
