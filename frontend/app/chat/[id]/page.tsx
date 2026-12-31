"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useStream } from "@langchain/react";
import { AIMessage, HumanMessage, type BaseMessage } from "@langchain/core/messages";
import { api } from "@/lib/api";
import { createTransport, PendingRun, toContent } from "@/lib/agent";
import {
  Conversation,
  ConversationContent,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation";
import { Message, MessageContent, MessageResponse } from "@/components/ai-elements/message";
import {
  PromptInput,
  PromptInputBody,
  PromptInputTextarea,
  PromptInputFooter,
  PromptInputSubmit,
  PromptInputHeader,
  PromptInputTools,
  PromptInputSelect,
  PromptInputSelectTrigger,
  PromptInputSelectValue,
  PromptInputSelectContent,
  PromptInputSelectItem,
  PromptInputActionMenu,
  PromptInputActionMenuTrigger,
  PromptInputActionMenuContent,
  PromptInputActionAddAttachments,
  PromptInputButton,
  usePromptInputAttachments,
} from "@/components/ai-elements/prompt-input";
import {
  ModelSelector,
  ModelSelectorTrigger,
  ModelSelectorContent,
  ModelSelectorInput,
  ModelSelectorList,
  ModelSelectorEmpty,
  ModelSelectorGroup,
  ModelSelectorItem,
  ModelSelectorLogo,
} from "@/components/ai-elements/model-selector";
import {
  Attachments,
  Attachment,
  AttachmentPreview,
  AttachmentInfo,
  AttachmentRemove,
} from "@/components/ai-elements/attachments";
import { AgentSteps } from "@/components/agent-steps";
import { citationPlugins, SourcesContext, sourcesOf } from "@/components/citation";
import type { RunOptions, SavedChat } from "@/lib/types";
import { Database, Plus, Cpu } from "lucide-react";

export default function ChatPage() {
  const { id } = useParams();
  const convId = parseInt(id as string);

  const { data: saved, error } = useQuery({
    queryKey: ["messages", convId],
    queryFn: () => api.conversations.getMessages(convId),
    enabled: !!convId,
    // useStream takes over from here. Read the chat again each time it is opened.
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });

  if (error) {
    return (
      <p role="alert" className="p-8 text-sm text-destructive">
        {error.message}
      </p>
    );
  }

  if (!saved) return null;

  return <Chat key={convId} convId={convId} saved={saved} />;
}

/** Split the messages into turns: a question, then everything the agent did. */
function toTurns(messages: BaseMessage[]) {
  const turns: { question?: BaseMessage; run: BaseMessage[] }[] = [];
  for (const message of messages) {
    if (message.type === "human") turns.push({ question: message, run: [] });
    else if (turns.length) turns[turns.length - 1].run.push(message);
    else turns.push({ run: [message] });
  }

  return turns;
}

function Chat({ convId, saved }: { convId: number; saved: SavedChat }) {
  const queryClient = useQueryClient();

  const [selectedModel, setSelectedModel] = useState<string>("");
  const [selectedProvider, setSelectedProvider] = useState<string>("");
  const [selectedNamespace, setSelectedNamespace] = useState<number | undefined>(
    saved.namespace_id ?? undefined,
  );

  const transport = useMemo(() => createTransport(convId), [convId]);
  const { messages, submit, isLoading, error } = useStream<{
    messages: BaseMessage[];
  }>({
    transport,
    threadId: String(convId),
    initialValues: { messages: saved.messages },
  });
  const turns = toTurns(messages);

  const { data: apiKeys = [] } = useQuery({
    queryKey: ["apiKeys"],
    queryFn: api.apiKeys.list,
  });

  const { data: namespaces = [] } = useQuery({
    queryKey: ["namespaces"],
    queryFn: api.kb.listNamespaces,
  });

  // Fetch models for the first available key if none selected
  const firstKey = apiKeys[0];
  const { data: models = [] } = useQuery({
    queryKey: ["models", firstKey?.id],
    queryFn: () => api.apiKeys.getModels(firstKey.id),
    enabled: !!firstKey && !selectedModel,
  });

  useEffect(() => {
    if (models.length > 0 && !selectedModel) {
      setSelectedModel(models[0].id);
      setSelectedProvider(firstKey.provider);
    }
  }, [models, selectedModel, firstKey]);

  const send = (content: PendingRun["content"], options: RunOptions) =>
    submit({ messages: [new HumanMessage({ content })] }, { config: { configurable: options } });

  // Send the first message handed over by the new chat page. The timer lets
  // React's development double-mount cancel the first attempt.
  useEffect(() => {
    const key = ["pendingRun", convId];
    const timer = setTimeout(() => {
      const pending = queryClient.getQueryData<PendingRun>(key);
      if (!pending) return;

      queryClient.removeQueries({ queryKey: key });
      setSelectedModel(pending.options.model);
      setSelectedProvider(pending.options.provider);
      setSelectedNamespace(pending.options.namespace_id);
      send(pending.content, pending.options);
    });

    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [convId]);

  const handleSubmit = async (msg: { text: string; files: any[] }) => {
    if (!msg.text && msg.files.length === 0) return;
    if (isLoading) return; // ignore double-submit while a run is active

    send(toContent(msg), {
      model: selectedModel,
      provider: selectedProvider,
      namespace_id: selectedNamespace,
    });
  };

  const handleModelSelect = (modelId: string, provider: string) => {
    setSelectedModel(modelId);
    setSelectedProvider(provider);
  };

  return (
    <div className="flex flex-1 flex-col min-h-0 bg-background">
      {/* Messages */}
      <Conversation className="flex-1 min-h-0">
        <ConversationContent className="max-w-3xl mx-auto w-full py-8">
          {turns.map(({ question, run }, index) => {
            const live = isLoading && index === turns.length - 1;
            const last = run.at(-1);
            // Text next to a tool call is a note, so it belongs to the steps.
            const answer = AIMessage.isInstance(last) && !last.tool_calls?.length ? last.text : "";

            return (
              <React.Fragment key={question?.id ?? index}>
                {question && (
                  <Message from="user">
                    <MessageContent>
                      <MessageResponse>{question.text}</MessageResponse>
                    </MessageContent>
                  </Message>
                )}
                {(live || run.length > 0) && (
                  <Message from="assistant">
                    <MessageContent>
                      <AgentSteps run={run} live={live} answering={!!answer} />
                      {answer && (
                        <SourcesContext value={sourcesOf(run)}>
                          <MessageResponse rehypePlugins={citationPlugins}>
                            {answer}
                          </MessageResponse>
                        </SourcesContext>
                      )}
                      {live && !answer && (
                        <div className="flex gap-1 items-center py-2">
                          <div className="size-1.5 bg-muted-foreground rounded-full animate-bounce" />
                          <div className="size-1.5 bg-muted-foreground rounded-full animate-bounce [animation-delay:0.2s]" />
                          <div className="size-1.5 bg-muted-foreground rounded-full animate-bounce [animation-delay:0.4s]" />
                        </div>
                      )}
                    </MessageContent>
                  </Message>
                )}
              </React.Fragment>
            );
          })}
          {!!error && !isLoading && (
            <p role="alert" className="text-sm text-destructive">
              {error instanceof Error ? error.message : "Could not get an answer"}
            </p>
          )}
        </ConversationContent>
        <ConversationScrollButton />
      </Conversation>

      {/* Input */}
      <div className="bg-background p-4 pb-6">
        <div className="max-w-3xl mx-auto w-full">
          <PromptInput onSubmit={handleSubmit}>
            <PromptInputHeader>
              <ChatPromptAttachments />
            </PromptInputHeader>
            <PromptInputBody>
              <PromptInputTextarea
                className="bg-transparent border-none shadow-none focus-visible:ring-0 min-h-[44px] py-3"
                placeholder="Ask anything..."
              />
            </PromptInputBody>
            <PromptInputFooter>
              <PromptInputTools>
                <PromptInputActionMenu>
                  <PromptInputActionMenuTrigger asChild>
                    <PromptInputButton tooltip="Add content">
                      <Plus className="size-4" />
                    </PromptInputButton>
                  </PromptInputActionMenuTrigger>
                  <PromptInputActionMenuContent>
                    <PromptInputActionAddAttachments label="Upload files" />
                  </PromptInputActionMenuContent>
                </PromptInputActionMenu>

                <div className="h-4 w-[1px] bg-border mx-1" />

                <ModelSelector>
                  <ModelSelectorTrigger asChild>
                    <PromptInputButton tooltip="Select model" className="gap-2 px-2 w-auto">
                      <Cpu className="size-4 text-muted-foreground" />
                      <span className="text-xs font-medium max-w-[100px] truncate">
                        {selectedModel || "Model"}
                      </span>
                    </PromptInputButton>
                  </ModelSelectorTrigger>
                  <ModelSelectorContent className="w-80">
                    <ModelSelectorInput placeholder="Search models..." />
                    <ModelSelectorList>
                      <ModelSelectorEmpty>No models found.</ModelSelectorEmpty>
                      {apiKeys.map((key) => (
                        <ModelGroup
                          key={key.id}
                          apiKeyId={key.id}
                          provider={key.provider}
                          onSelect={handleModelSelect}
                          selectedModel={selectedModel}
                        />
                      ))}
                    </ModelSelectorList>
                  </ModelSelectorContent>
                </ModelSelector>

                <div className="h-4 w-[1px] bg-border mx-1" />

                <PromptInputSelect
                  value={selectedNamespace?.toString()}
                  onValueChange={(v) => setSelectedNamespace(v ? parseInt(v) : undefined)}
                >
                  <PromptInputSelectTrigger className="h-8 gap-2 text-xs border-none shadow-none focus:ring-0 hover:bg-accent px-2">
                    <Database className="size-4 text-muted-foreground" />
                    <PromptInputSelectValue placeholder="Knowledge Base" />
                  </PromptInputSelectTrigger>
                  <PromptInputSelectContent>
                    {namespaces.map((ns) => (
                      <PromptInputSelectItem key={ns.id} value={ns.id.toString()}>
                        {ns.name}
                      </PromptInputSelectItem>
                    ))}
                  </PromptInputSelectContent>
                </PromptInputSelect>
              </PromptInputTools>
              <PromptInputSubmit
                status={isLoading ? "submitted" : undefined}
                className="bg-primary text-primary-foreground rounded-md shadow-none"
              />
            </PromptInputFooter>
          </PromptInput>
        </div>
      </div>
    </div>
  );
}

function ModelGroup({
  apiKeyId,
  provider,
  onSelect,
  selectedModel,
}: {
  apiKeyId: number;
  provider: string;
  onSelect: (id: string, provider: string) => void;
  selectedModel: string;
}) {
  const { data: models = [] } = useQuery({
    queryKey: ["models", apiKeyId],
    queryFn: () => api.apiKeys.getModels(apiKeyId),
  });

  return (
    <ModelSelectorGroup heading={provider.toUpperCase()}>
      {models.map((m) => (
        <ModelSelectorItem
          key={m.id}
          value={m.id}
          onSelect={() => onSelect(m.id, provider)}
          className={selectedModel === m.id ? "bg-accent" : ""}
        >
          <ModelSelectorLogo provider={provider} className="mr-2" />
          <span>{m.display_name}</span>
        </ModelSelectorItem>
      ))}
    </ModelSelectorGroup>
  );
}

function ChatPromptAttachments() {
  const { files, remove } = usePromptInputAttachments();

  if (files.length === 0) return null;

  return (
    <Attachments variant="inline" className="px-3 pt-2">
      {files.map((file) => (
        <Attachment key={file.id} data={file} onRemove={() => remove(file.id)}>
          <AttachmentPreview />
          <AttachmentInfo />
          <AttachmentRemove />
        </Attachment>
      ))}
    </Attachments>
  );
}
