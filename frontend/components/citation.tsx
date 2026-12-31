"use client";

import { createContext, useContext } from "react";
import { useQuery } from "@tanstack/react-query";
import type { Element, ElementContent, Root, RootContent } from "hast";
import { ToolMessage, type BaseMessage } from "@langchain/core/messages";
import { defaultRehypePlugins } from "streamdown";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { api } from "@/lib/api";
import { Spinner } from "@/components/ui/spinner";
import type { Source } from "@/lib/types";

/** The passages one answer can cite, by number. */
export const SourcesContext = createContext<Map<number, Source>>(new Map());

export function sourcesOf(run: BaseMessage[]) {
  const sources: Source[] = run
    .filter((message) => ToolMessage.isInstance(message))
    .flatMap((message) => message.artifact ?? []);

  return new Map(sources.map((source) => [source.n, source]));
}

/** Turn "[1]" and "[1, 2]" in text into <cite> elements. Code and links stay as they are. */
function rehypeCitations() {
  const cite = (n: string): Element => ({
    type: "element",
    tagName: "cite",
    properties: {},
    children: [{ type: "text", value: n }],
  });

  const visit = (parent: Root | Element) => {
    const children = (parent.children as RootContent[]).flatMap((child): RootContent[] => {
      if (child.type === "element" && !["code", "pre", "a", "cite"].includes(child.tagName)) {
        visit(child);
      }
      if (child.type !== "text") return [child];

      // Odd parts are the numbers inside the brackets.
      return child.value
        .split(/\[(\d+(?:,\s*\d+)*)\]/)
        .flatMap((part, i): RootContent[] =>
          i % 2 ? part.split(/,\s*/).map(cite) : part ? [{ type: "text", value: part }] : [],
        );
    });
    parent.children = children as ElementContent[];
  };

  return visit;
}

export const citationPlugins = [...Object.values(defaultRehypePlugins), rehypeCitations];

/** A number in the answer. Click it to see the file, the page and the passage. */
export function Citation({ children }: { children?: React.ReactNode }) {
  const source = useContext(SourcesContext).get(Number(children));
  if (!source) return <>[{children}]</>;

  return (
    <Popover>
      <PopoverTrigger
        aria-label={`Source ${source.n}: ${source.source}`}
        className="mx-0.5 cursor-pointer rounded bg-muted px-1.5 align-super text-[10px] leading-4 font-medium text-muted-foreground hover:bg-accent hover:text-foreground"
      >
        {source.n}
      </PopoverTrigger>
      <PopoverContent className="w-80">
        <Passage source={source} />
      </PopoverContent>
    </Popover>
  );
}

/** The full passage. Its short start shows while it loads, or when it can't be loaded. */
function Passage({ source }: { source: Source }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["passage", source.namespace_id, source.id],
    queryFn: () => api.kb.getPassage(source.namespace_id!, source.id!),
    enabled: !!source.id && !!source.namespace_id,
    staleTime: Infinity, // A stored passage never changes.
    retry: false,
  });

  return (
    <>
      <p className="font-medium break-words">{source.source}</p>
      <p
        aria-busy={isLoading}
        className="max-h-72 overflow-y-auto text-xs break-words whitespace-pre-line text-muted-foreground"
      >
        {data?.text ?? `${source.snippet}...`}
      </p>
      {isLoading && (
        <p role="status" className="flex items-center gap-1.5 text-xs">
          <Spinner className="size-3" aria-hidden /> Loading the full text...
        </p>
      )}
      {error && (
        <p role="alert" className="text-xs text-destructive">
          Could not load the full text: {error.message}
        </p>
      )}
    </>
  );
}
