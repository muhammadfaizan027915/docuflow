import type { BaseMessage } from "@langchain/core/messages";

export interface User {
  id: number;
  name: string;
  email: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface Conversation {
  id: number;
  title: string;
  created_at: string;
}

/** One passage the search tool found: the artifact of its ToolMessage. */
export interface Source {
  n: number;
  /** Where the full text is. Chats saved before 2026-12-31 have neither. */
  id?: string;
  namespace_id?: number;
  source: string;
  snippet: string;
}

/** A saved chat, as LangChain messages. */
export interface SavedChat {
  messages: BaseMessage[];
  namespace_id: number | null;
}

/** config.configurable of a run: what the backend needs besides the message. */
export interface RunOptions extends Record<string, unknown> {
  model: string;
  provider: string;
  namespace_id?: number;
}

export interface ApiKey {
  id: number;
  provider: string;
}

export interface ApiKeyModel {
  id: string;
  display_name: string;
  description: string;
}

export interface Namespace {
  id: number;
  name: string;
  pinecone_ref: string;
  created_at: string;
}

export interface Document {
  id: number;
  filename: string;
  file_type: string;
  file_url: string;
  created_at: string;
}

export interface KnowledgeBase {
  id: number;
  created_at: string;
  namespaces: Namespace[];
}
