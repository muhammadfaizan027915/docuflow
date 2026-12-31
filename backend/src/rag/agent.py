from typing import Iterator, List

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ToolCallLimitMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.tools import BaseTool

from src.knowledge_base.models import Namespace
from src.prompts.system import AGENT_SYSTEM_PROMPT, CHAT_SYSTEM_PROMPT
from src.rag.search_tool import KnowledgeBaseSearchTool

MAX_SEARCHES = 6


class HideEarlierSearches(AgentMiddleware):
    """Send earlier turns as plain text. Their passages would cost tokens on every
    call, and their citation numbers would clash with this turn's."""

    def wrap_model_call(self, request, handler):
        start = max(i for i, m in enumerate(request.messages) if isinstance(m, HumanMessage))
        earlier = []
        for message in request.messages[:start]:
            if isinstance(message, HumanMessage):
                earlier.append(message)
            elif isinstance(message, AIMessage) and message.text and not message.tool_calls:
                earlier.append(AIMessage(message.text))

        return handler(request.override(messages=earlier + request.messages[start:]))


class ChatAgent:
    """Only the model, with no tools. For chats without a knowledge base."""

    def __init__(self, model: BaseChatModel):
        self.model = model

    def system_prompt(self) -> str:
        return CHAT_SYSTEM_PROMPT

    def tools(self) -> List[BaseTool]:
        return []

    def middleware(self) -> List[AgentMiddleware]:
        return [HideEarlierSearches()]

    def stream(self, messages: List[BaseMessage]) -> Iterator:
        agent = create_agent(
            self.model,
            tools=self.tools(),
            system_prompt=self.system_prompt(),
            middleware=self.middleware(),
        )

        return agent.stream({"messages": messages}, stream_mode=["values", "messages"])


class DocumentAgent(ChatAgent):
    """The model answers, or calls the search tool, reads the result and decides again."""

    def __init__(self, model: BaseChatModel, pinecone_key: str, namespace: Namespace):
        super().__init__(model)
        self.pinecone_key = pinecone_key
        self.namespace = namespace

    def system_prompt(self) -> str:
        documents = "\n".join(f"- {document.filename}" for document in self.namespace.documents)
        return AGENT_SYSTEM_PROMPT + (documents or "(none listed)")

    def tools(self) -> List[BaseTool]:
        return [
            KnowledgeBaseSearchTool(
                pinecone_key=self.pinecone_key,
                pinecone_ref=self.namespace.pinecone_ref,
                namespace_id=self.namespace.id,
            )
        ]

    def middleware(self) -> List[AgentMiddleware]:
        # Over the limit a call gets an error back, and the model has to answer.
        return [*super().middleware(), ToolCallLimitMiddleware(run_limit=MAX_SEARCHES)]
