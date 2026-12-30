from dataclasses import dataclass, field
from typing import Any, Dict

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel


@dataclass(frozen=True)
class Provider:
    """A company whose chat models the user can pick."""

    langchain_name: str
    # Go to the LangChain chat model as they are.
    options: Dict[str, Any] = field(default_factory=dict)
    # What the page lists, by model id.
    models: Dict[str, Dict[str, str]] = field(default_factory=dict)

    @staticmethod
    def find(name: str) -> "Provider":
        provider = PROVIDERS.get(name.lower())
        if not provider:
            raise ValueError(f"Unknown provider: {name}")

        return provider

    def chat_model(self, model: str, api_key: str) -> BaseChatModel:
        return init_chat_model(
            model,
            model_provider=self.langchain_name,
            api_key=api_key,
            # Same content blocks (text, reasoning, tool_call) from every provider.
            output_version="v1",
            **self.options,
        )


PROVIDERS = {
    "google": Provider(
        langchain_name="google_genai",
        # -1 lets the model choose. Unset, newer Flash models do not think at all.
        options={"include_thoughts": True, "thinking_budget": -1},
        models={
            "gemini-2.5-flash": {
                "display_name": "Gemini 2.5 Flash",
                "description": "Fast and efficient, good for most tasks",
            },
            "gemini-2.5-pro": {
                "display_name": "Gemini 2.5 Pro",
                "description": "Most capable, best for complex tasks",
            },
            "gemini-2.5-flash-lite": {
                "display_name": "Gemini 2.5 Flash Lite",
                "description": "Lightest and fastest, good for simple tasks",
            },
        },
    ),
    "openai": Provider(langchain_name="openai"),
    "anthropic": Provider(langchain_name="anthropic"),
}
