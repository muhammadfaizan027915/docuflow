from abc import ABC, abstractmethod
from typing import List, Dict, Iterator

class BaseLLMProvider(ABC):
    SUPPORTED_MODELS: dict = {}

    @abstractmethod
    def chat(self, messages: List[Dict], model: str) -> str:
        """
        Send messages to LLM and return response.
        Each message can be:
        - Text only: {"role": "user", "content": "text"}
        - Multimodal: {"role": "user", "content": [
            {"type": "text", "text": "..."},
            {"type": "file", "base64": "...", "mime_type": "image/png"}
          ]}
        """
        pass
    
    def stream_chat(self, messages: List[Dict], model: str) -> Iterator[str]:
        """
        Yield the response incrementally as text chunks.
        Default falls back to chat() and yields the full response as one
        chunk — override per-provider for real token-level streaming.
        """
        yield self.chat(messages, model)