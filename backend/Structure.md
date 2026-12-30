```
src/
├── main.py                 app, CORS, routers
├── config.py               settings from .env
├── database.py             SQLAlchemy session
├── core/security.py        login tokens
├── auth/                   register, login, get_current_user
├── users/                  user table, /users/me
├── api_keys/               the user's provider keys
├── chat/
│   ├── router.py           endpoints
│   ├── deps.py             finds the chat in the URL, or 404
│   ├── service.py          create, list, delete chats; read their messages
│   ├── attachments.py      a file added to one message
│   ├── pipeline.py         ChatRun: runs the agent, streams its steps, saves the chat
│   ├── messages.py         a message as the page shows it
│   ├── schemas.py
│   ├── models.py
│   └── repository.py
├── rag/
│   ├── agent.py            ChatAgent, and DocumentAgent that can search
│   └── search_tool.py      the search tool the model calls
├── prompts/system.py       system prompts
├── providers/factory.py    LangChain chat models (Google, OpenAI, Anthropic)
├── knowledge_base/         namespaces and document upload
├── ingestion/pipeline.py   file -> text chunks
└── vectorstore/pinecone.py store and search chunks
```

One chat message: `chat/router.py` -> `chat/pipeline.py` -> `rag/agent.py` -> `rag/search_tool.py` -> `vectorstore/pinecone.py`
