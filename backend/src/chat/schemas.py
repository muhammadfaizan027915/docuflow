import base64
from datetime import datetime
from typing import Any, List, Literal, Optional, Union

from fastapi import HTTPException
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str


class ConversationResponse(BaseModel):
    id: int
    title: str
    created_at: datetime

    class Config:
        from_attributes = True


class MessagesResponse(BaseModel):
    messages: List[dict[str, Any]]
    namespace_id: Optional[int] = None


# What LangChain's useStream() posts for one run:
# {"input": {"messages": [human]}, "config": {"configurable": options}}


class TextBlock(BaseModel):
    type: Literal["text"]
    text: str

    def to_langchain(self) -> dict:
        return self.model_dump()


class FileBlock(BaseModel):
    type: Literal["image", "file"]
    base64: str
    mime_type: str

    def to_langchain(self) -> dict:
        """Every provider reads text, so text files go in as text."""
        if not self.mime_type.startswith("text/"):
            return self.model_dump()

        try:
            text = base64.b64decode(self.base64).decode("utf-8", errors="replace")
        except ValueError:
            raise HTTPException(status_code=400, detail="The attached file is damaged")

        # In a tag, so it is not mistaken for the question.
        return {"type": "text", "text": f"<attached_file>\n{text}\n</attached_file>"}


class HumanInput(BaseModel):
    type: Literal["human"]
    id: Optional[str] = None
    content: Union[str, List[Union[TextBlock, FileBlock]]]

    def to_langchain(self) -> HumanMessage:
        if isinstance(self.content, str):
            return HumanMessage(self.content, id=self.id)

        content = [block.to_langchain() for block in self.content]
        # The typed text is always the first block, even when it is empty.
        if not self.content or self.content[0].type != "text":
            content.insert(0, {"type": "text", "text": ""})

        return HumanMessage(content, id=self.id)


class RunInput(BaseModel):
    messages: List[HumanInput] = Field(min_length=1, max_length=1)


class RunOptions(BaseModel):
    model: str
    provider: str
    namespace_id: Optional[int] = None


class RunConfig(BaseModel):
    configurable: RunOptions


class RunRequest(BaseModel):
    input: RunInput
    config: RunConfig
