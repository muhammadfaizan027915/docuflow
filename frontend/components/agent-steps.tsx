"use client";

import { AIMessage, ToolMessage, type BaseMessage } from "@langchain/core/messages";
import type { Source } from "@/lib/types";
import {
  ChainOfThought,
  ChainOfThoughtContent,
  ChainOfThoughtHeader,
  ChainOfThoughtStep,
} from "@/components/ai-elements/chain-of-thought";
import { MessageResponse } from "@/components/ai-elements/message";
import { Brain, Search } from "lucide-react";

/** The model's reasoning. The backend sends LangChain's standard content blocks. */
function reasoningOf(message: AIMessage) {
  if (!Array.isArray(message.content)) return "";

  return message.content
    .map((block) => (block.type === "reasoning" ? String(block.reasoning ?? "") : ""))
    .join("");
}

/** Shows what the agent did in one turn: its thinking and its tool calls. */
export function AgentSteps({
  run,
  live,
  answering,
}: {
  run: BaseMessage[];
  live: boolean;
  answering: boolean;
}) {
  const results = new Map(
    run.filter((m) => ToolMessage.isInstance(m)).map((m) => [m.tool_call_id, m]),
  );
  const turns = run
    .filter((m) => AIMessage.isInstance(m))
    .map((message) => {
      const calls = message.tool_calls ?? [];
      const note = calls.length ? message.text : "";

      return {
        id: message.id,
        calls,
        thought: [reasoningOf(message), note].filter(Boolean).join("\n\n"),
      };
    });

  const calls = turns.flatMap((turn) => turn.calls);
  const pending = calls.find((call) => !results.has(call.id ?? ""));

  let title =
    calls.length === 0
      ? "Answered without searching"
      : `${calls.length} knowledge base ${calls.length === 1 ? "search" : "searches"}`;
  if (live) {
    title = answering
      ? "Writing the answer..."
      : pending
        ? `Searching: ${pending.args.query ?? ""}...`
        : "Thinking...";
  } else if (calls.length === 0 && !turns.some((turn) => turn.thought)) {
    return null; // Nothing to open.
  }

  return (
    <ChainOfThought defaultOpen={live} className="mb-3">
      <ChainOfThoughtHeader>
        <span aria-live="polite">{title}</span>
      </ChainOfThoughtHeader>
      <ChainOfThoughtContent>
        {turns.map((turn, index) => (
          <div key={turn.id ?? index} className="space-y-3">
            {turn.thought && (
              <ChainOfThoughtStep
                icon={Brain}
                label="Thinking"
                description={<MessageResponse className="text-xs">{turn.thought}</MessageResponse>}
                status={
                  live && !answering && !turn.calls.length && index === turns.length - 1
                    ? "active"
                    : "complete"
                }
              />
            )}
            {turn.calls.map((call) => {
              const result = results.get(call.id ?? "");

              return (
                <ChainOfThoughtStep
                  key={call.id}
                  icon={Search}
                  label={`Searching: ${call.args.query ?? ""}`}
                  description={
                    <>
                      <code>{call.name}</code> {call.args.reason}
                    </>
                  }
                  status={live && !result ? "active" : "complete"}
                >
                  {result && <SearchResult result={result} />}
                </ChainOfThoughtStep>
              );
            })}
          </div>
        ))}
      </ChainOfThoughtContent>
    </ChainOfThought>
  );
}

function SearchResult({ result }: { result: ToolMessage }) {
  if (result.status === "error") {
    return <p className="text-xs text-muted-foreground">Search was not run</p>;
  }

  const sources: Source[] = result.artifact ?? [];

  return (
    <details className="text-xs text-muted-foreground">
      <summary className="cursor-pointer">
        {sources.length === 0
          ? "Nothing found"
          : `${sources.length} ${sources.length === 1 ? "passage" : "passages"} found`}
      </summary>
      <ul className="mt-2 space-y-2">
        {sources.map((source) => (
          <li key={source.n}>
            <span className="font-medium">
              [{source.n}] {source.source}
            </span>
            <p className="line-clamp-2">{source.snippet}</p>
          </li>
        ))}
      </ul>
    </details>
  );
}
