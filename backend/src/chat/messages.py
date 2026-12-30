from typing import Dict

from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage


class ShownMessage:
    """A LangChain message as the page shows it and the database keeps it."""

    def __init__(self, message: BaseMessage):
        self.message = message

    def typed_text(self) -> str:
        """What the user typed. It is the first block; attached files follow it."""
        content = self.message.content
        return content if isinstance(content, str) else content[0]["text"]

    def without_bulk(self) -> BaseMessage:
        """Drop what the page never shows: attached files and the full passages
        (their snippets are in the artifact)."""
        if isinstance(self.message, HumanMessage):
            return self.message.model_copy(update={"content": self.typed_text()})

        if isinstance(self.message, ToolMessage) and self.message.status == "success":
            return self.message.model_copy(update={"content": ""})

        return self.message

    def to_page(self) -> Dict:
        return self.without_bulk().model_dump(mode="json")
