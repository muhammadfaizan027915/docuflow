import { FetchStreamTransport } from "@langchain/langgraph-sdk/ui";
import type { HumanMessage } from "@langchain/core/messages";
import { API_BASE_URL, authFetch } from "./api";
import type { RunOptions } from "./types";

/** Lets LangChain's useStream() run the agent of one conversation on our backend. */
export const createTransport = (conversationId: number) =>
  new FetchStreamTransport({
    apiUrl: `${API_BASE_URL}/conversations/${conversationId}/chat/stream`,
    fetch: authFetch,
  });

export interface PendingRun {
  content: HumanMessage["content"];
  options: RunOptions;
}

/** Turn what the prompt box gives us into LangChain message content. */
export function toContent(message: {
  text: string;
  files: { url: string; mediaType: string }[];
}): HumanMessage["content"] {
  const file = message.files[0];
  if (!file?.url.startsWith("data:")) return message.text;

  return [
    { type: "text", text: message.text },
    {
      type: file.mediaType.startsWith("image/") ? "image" : "file",
      base64: file.url.split(",")[1],
      mime_type: file.mediaType,
    },
  ];
}
