"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronDown, Loader2 } from "lucide-react";
import { ChatComposer } from "@/components/chat/chat-composer";
import { ChatMessageCard } from "@/components/chat/chat-message-card";
import type {
  AgentSpec,
  ChatStreamEvent,
  ChatTurn,
  ThreadSummaryRecord,
} from "@/lib/ge3s-types";
import { CHAT_STARTERS } from "@/lib/sample-presets";
import { consumeSSE } from "@/lib/sse-client";

interface ChatViewProps {
  agents: AgentSpec[];
  threadId: string | null;
  initialTurns: ChatTurn[];
  threadSummary?: ThreadSummaryRecord | null;
  loadingThread?: boolean;
  onThreadResolved?: (threadId: string) => void;
  onRunComplete?: () => void;
}

export function ChatView({
  agents,
  threadId,
  initialTurns,
  threadSummary = null,
  loadingThread = false,
  onThreadResolved,
  onRunComplete,
}: ChatViewProps) {
  const [turns, setTurns] = useState<ChatTurn[]>(initialTurns);
  const [input, setInput] = useState("");
  const [preferredAgent, setPreferredAgent] = useState<string>("auto");
  const [useMemory, setUseMemory] = useState(true);
  const [showSummary, setShowSummary] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const activeThreadIdRef = useRef<string | null>(threadId);
  const bottomRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: loading ? "auto" : "smooth" });
  }, [turns, loading]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  function stopStreaming() {
    abortRef.current?.abort();
    abortRef.current = null;
  }

  function updateAssistantTurn(turnId: string, updater: (prev: ChatTurn) => ChatTurn) {
    setTurns((prev) => prev.map((t) => (t.id === turnId ? updater(t) : t)));
  }

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    const userTurn: ChatTurn = { id: crypto.randomUUID(), role: "user", content: trimmed };
    const assistantId = crypto.randomUUID();
    const placeholderTurn: ChatTurn = {
      id: assistantId,
      role: "assistant",
      content: "",
      streaming: true,
      statusText: "Thinking...",
    };

    const nextHistory = turns
      .filter((t) => t.content.trim().length > 0)
      .map((t) => ({ role: t.role, content: t.content }));

    setTurns((prev) => [...prev, userTurn, placeholderTurn]);
    setInput("");
    setError(null);
    setLoading(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const res = await fetch("/api/ge3s/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({
          message: trimmed,
          thread_id: activeThreadIdRef.current,
          history: nextHistory,
          preferred_agent: preferredAgent === "auto" ? null : preferredAgent,
          use_memory: useMemory,
        }),
        signal: controller.signal,
      });

      if (!res.ok) {
        const errBody = await res.json().catch(() => null);
        throw new Error(errBody?.error?.message || `Request failed (${res.status})`);
      }

      let streamFailedMessage: string | null = null;

      await consumeSSE(res, (raw) => {
        const evt = raw as ChatStreamEvent;
        switch (evt.event) {
          case "status":
            updateAssistantTurn(assistantId, (prev) => ({
              ...prev,
              statusText: evt.data.message,
            }));
            break;
          case "thread":
            if (evt.data.thread_id) {
              activeThreadIdRef.current = evt.data.thread_id;
              onThreadResolved?.(evt.data.thread_id);
            }
            updateAssistantTurn(assistantId, (prev) => ({
              ...prev,
              memories_used: evt.data.memories_used,
              thread_compacted: evt.data.thread_compacted,
            }));
            break;
          case "routing":
            updateAssistantTurn(assistantId, (prev) => ({
              ...prev,
              mode: evt.data.mode,
              routing_reasoning: evt.data.reasoning,
              invoked_agent: evt.data.agent_name ?? prev.invoked_agent,
            }));
            break;
          case "agent_result":
            updateAssistantTurn(assistantId, (prev) => {
              const existing = prev.agent_runs ?? (prev.agent_run ? [prev.agent_run] : []);
              const alreadyPresent = existing.some((r) => r.run_id === evt.data.agent_run.run_id);
              const nextRuns = alreadyPresent ? existing : [...existing, evt.data.agent_run];
              const mergedWarnings = Array.from(
                new Set([...(prev.warnings ?? []), ...(evt.data.warnings ?? [])]),
              );
              return {
                ...prev,
                invoked_agent: prev.invoked_agent ?? evt.data.invoked_agent,
                tool_suite: prev.tool_suite ?? evt.data.tool_suite,
                agent_run: prev.agent_run ?? evt.data.agent_run,
                agent_runs: nextRuns,
                schema_repairs: (prev.schema_repairs ?? 0) + (evt.data.repaired ? 1 : 0),
                warnings: mergedWarnings,
              };
            });
            break;
          case "token":
            updateAssistantTurn(assistantId, (prev) => ({
              ...prev,
              content: prev.content + evt.data.delta,
              statusText: undefined,
            }));
            break;
          case "done":
            if (evt.data.thread_id) {
              activeThreadIdRef.current = evt.data.thread_id;
              onThreadResolved?.(evt.data.thread_id);
            }
            updateAssistantTurn(assistantId, (prev) => ({
              ...prev,
              streaming: false,
              statusText: undefined,
              mode: evt.data.mode,
              routing_reasoning: evt.data.routing_reasoning,
              invoked_agent: evt.data.invoked_agent ?? prev.invoked_agent,
              tool_suite: evt.data.tool_suite ?? prev.tool_suite,
              schema_repairs: evt.data.schema_repairs ?? prev.schema_repairs,
              thread_compacted: evt.data.thread_compacted ?? prev.thread_compacted,
              total_tokens: evt.data.total_tokens,
              cache_read_tokens: evt.data.cache_read_tokens,
              memories_used: evt.data.memories_used ?? prev.memories_used,
              total_ai_credits: evt.data.total_ai_credits,
              total_latency_ms: evt.data.total_latency_ms,
              warnings: evt.data.warnings,
            }));
            onRunComplete?.();
            break;
          case "error":
            streamFailedMessage = evt.data.message || "Something went wrong while generating.";
            break;
          default:
            break;
        }
      });

      if (streamFailedMessage) {
        throw new Error(streamFailedMessage);
      }

      updateAssistantTurn(assistantId, (prev) => ({
        ...prev,
        streaming: false,
        statusText: undefined,
      }));
    } catch (err) {
      const isAbort = err instanceof DOMException && err.name === "AbortError";
      if (isAbort) {
        updateAssistantTurn(assistantId, (prev) => ({
          ...prev,
          streaming: false,
          statusText: undefined,
          content: prev.content || "_Stopped._",
        }));
      } else {
        setError(err instanceof Error ? err.message : "Could not reach GE³S AI.");
        setTurns((prev) => prev.filter((t) => t.id !== assistantId || t.content.length > 0));
        updateAssistantTurn(assistantId, (prev) => ({
          ...prev,
          streaming: false,
          statusText: undefined,
        }));
      }
    } finally {
      abortRef.current = null;
      setLoading(false);
    }
  }

  if (loadingThread) {
    return (
      <div className="flex flex-1 items-center justify-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="size-4 animate-spin text-primary" />
        <span>Loading conversation...</span>
      </div>
    );
  }

  if (turns.length === 0) {
    return (
      <div className="flex min-h-0 flex-1 flex-col items-center justify-center overflow-y-auto px-4 pb-12 sm:px-6">
        <div className="w-full max-w-[740px] space-y-6">
          <h2 className="text-center font-heading text-2xl font-semibold tracking-tight text-foreground sm:text-[30px]">
            What can I help with?
          </h2>

          <ChatComposer
            value={input}
            onChange={setInput}
            onSubmit={() => sendMessage(input)}
            onStop={stopStreaming}
            loading={loading}
            agents={agents}
            preferredAgent={preferredAgent}
            onPreferredAgentChange={setPreferredAgent}
            useMemory={useMemory}
            onToggleMemory={() => setUseMemory((prev) => !prev)}
            autoFocus
          />

          {error && (
            <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-2.5 text-center text-xs text-destructive">
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-center gap-2">
            {CHAT_STARTERS.map((starter) => (
              <button
                key={starter.label}
                type="button"
                onClick={() => sendMessage(starter.prompt)}
                className="rounded-full border border-border bg-card/60 px-3.5 py-1.5 text-xs text-muted-foreground transition-colors hover:border-foreground/25 hover:bg-muted hover:text-foreground"
              >
                {starter.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pt-5 pb-10 sm:px-6">
        <div className="mx-auto w-full max-w-[740px] space-y-8">
          {threadSummary && (
            <div className="rounded-2xl border border-border bg-muted/50 px-4 py-2.5 text-xs">
              <button
                type="button"
                onClick={() => setShowSummary((prev) => !prev)}
                className="flex w-full items-center justify-between gap-2 text-left text-muted-foreground hover:text-foreground"
              >
                <span>
                  Earlier context summarized ({threadSummary.verified_facts.length} verified facts)
                </span>
                <ChevronDown
                  className={`size-3.5 transition-transform ${showSummary ? "rotate-180" : ""}`}
                />
              </button>
              {showSummary && (
                <div className="mt-2.5 space-y-1.5 border-t border-border pt-2.5 text-foreground/90">
                  {threadSummary.session_goal && <p>{threadSummary.session_goal}</p>}
                  {threadSummary.verified_facts.length > 0 && (
                    <ul className="list-disc space-y-0.5 pl-4 text-muted-foreground">
                      {threadSummary.verified_facts.map((fact, idx) => (
                        <li key={idx}>{fact}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          )}

          {turns.map((turn) => (
            <ChatMessageCard key={turn.id} turn={turn} />
          ))}

          {error && (
            <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-2.5 text-xs text-destructive">
              {error}
            </div>
          )}

          <div ref={bottomRef} className="h-2" />
        </div>
      </div>

      <div className="shrink-0 bg-gradient-to-t from-background via-background/95 to-transparent px-4 pt-2 pb-3.5 sm:px-6">
        <ChatComposer
          value={input}
          onChange={setInput}
          onSubmit={() => sendMessage(input)}
          onStop={stopStreaming}
          loading={loading}
          agents={agents}
          preferredAgent={preferredAgent}
          onPreferredAgentChange={setPreferredAgent}
          useMemory={useMemory}
          onToggleMemory={() => setUseMemory((prev) => !prev)}
        />
        <p className="mt-2 text-center text-[11px] text-muted-foreground/60">
          GE³S AI can make mistakes. Verify critical regulatory filings.
        </p>
      </div>
    </div>
  );
}
