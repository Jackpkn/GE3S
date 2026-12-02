"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, Brain, ChevronDown, Layers, Loader2, Sparkles, Square } from "lucide-react";
import { ChatMessageCard } from "@/components/chat/chat-message-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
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
      statusText: "Connecting to GE³S AI...",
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
              return {
                ...prev,
                invoked_agent: prev.invoked_agent ?? evt.data.invoked_agent,
                tool_suite: prev.tool_suite ?? evt.data.tool_suite,
                agent_run: prev.agent_run ?? evt.data.agent_run,
                agent_runs: nextRuns,
                schema_repairs: (prev.schema_repairs ?? 0) + (evt.data.repaired ? 1 : 0),
                warnings: evt.data.warnings,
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
            streamFailedMessage = evt.data.message || "Streaming error occurred.";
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
          content: prev.content || "_Generation stopped._",
        }));
      } else {
        setError(err instanceof Error ? err.message : "Failed to reach GE3S AI.");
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

  return (
    <div className="flex h-[calc(100vh-5.75rem)] min-h-[520px] flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Select
            value={preferredAgent}
            onValueChange={(val) => {
              if (val) setPreferredAgent(val);
            }}
          >
            <SelectTrigger className="h-8 w-60 bg-card text-xs">
              <SelectValue placeholder="Auto-route across 10 agents" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="auto">Auto-route (all {agents.length || 10} agents)</SelectItem>
              {agents.map((agent) => (
                <SelectItem key={agent.name} value={agent.name}>
                  <span className="font-mono text-xs">{agent.name}</span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Button
            type="button"
            variant={useMemory ? "secondary" : "outline"}
            size="sm"
            onClick={() => setUseMemory((prev) => !prev)}
            className={`h-8 gap-1.5 text-xs ${
              useMemory ? "border border-primary/25 bg-primary/10 text-primary" : "text-muted-foreground"
            }`}
            title="Toggle cross-thread organization memory retrieval and extraction"
          >
            <Brain className="size-3.5" />
            Memory {useMemory ? "On" : "Off"}
          </Button>
        </div>

        <span className="font-mono text-[11px] text-muted-foreground">
          Parallel 1–3 agents · Verifier repair · Prefix-cached
        </span>
      </div>

      {threadSummary && (
        <div className="rounded-xl border border-primary/20 bg-primary/5 px-3.5 py-2 text-xs">
          <button
            type="button"
            onClick={() => setShowSummary((prev) => !prev)}
            className="flex w-full items-center justify-between gap-2 text-left"
          >
            <span className="flex items-center gap-2 font-medium text-primary">
              <Layers className="size-3.5 shrink-0" />
              <span>
                Compacted working memory ({threadSummary.compacted_message_count} older msgs ·{" "}
                {threadSummary.verified_facts.length} verified facts)
              </span>
            </span>
            <ChevronDown
              className={`size-3.5 text-primary transition-transform ${showSummary ? "rotate-180" : ""}`}
            />
          </button>
          {showSummary && (
            <div className="mt-2 space-y-1.5 border-t border-primary/15 pt-2 text-[11px] text-foreground/90">
              {threadSummary.session_goal && (
                <p>
                  <span className="font-semibold">Goal:</span> {threadSummary.session_goal}
                </p>
              )}
              {threadSummary.verified_facts.length > 0 && (
                <div>
                  <span className="font-semibold">Verified facts:</span>
                  <ul className="mt-0.5 list-disc pl-4">
                    {threadSummary.verified_facts.map((fact, idx) => (
                      <li key={idx}>{fact}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      <Card className="flex min-h-0 flex-1 flex-col overflow-hidden border-border/80 bg-card/60">
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {loadingThread ? (
            <div className="flex h-full items-center justify-center gap-2 text-xs text-muted-foreground">
              <Loader2 className="size-4 animate-spin text-primary" />
              Loading thread history...
            </div>
          ) : turns.length === 0 ? (
            <div className="mx-auto flex max-w-2xl flex-col items-center justify-center py-8 text-center">
              <div className="mb-3 flex size-11 items-center justify-center rounded-2xl bg-primary/10 text-primary ring-1 ring-primary/20">
                <Sparkles className="size-5" />
              </div>
              <h3 className="text-base font-semibold">Ask GE³S AI about emissions, ESG, or risk</h3>
              <p className="mt-1 max-w-md text-xs leading-relaxed text-muted-foreground">
                Each conversation is saved as a multi-agent thread in the sidebar. Organization
                facts, preferred EF sources, and verified outcomes persist across threads in Org
                Memory.
              </p>
              <div className="mt-6 grid w-full grid-cols-1 gap-2.5 sm:grid-cols-2">
                {CHAT_STARTERS.map((starter) => (
                  <button
                    key={starter.label}
                    type="button"
                    onClick={() => sendMessage(starter.prompt)}
                    className="group rounded-xl border border-border bg-card p-3.5 text-left transition-all hover:border-primary/40 hover:bg-accent/40 hover:shadow-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-foreground group-hover:text-primary">
                        {starter.label}
                      </span>
                      <Badge variant="secondary" className="text-[10px]">
                        {starter.tool}
                      </Badge>
                    </div>
                    <p className="mt-1.5 line-clamp-2 text-xs text-muted-foreground">
                      {starter.prompt}
                    </p>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            turns.map((turn) => <ChatMessageCard key={turn.id} turn={turn} />)
          )}

          {error && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/5 px-3.5 py-2.5 text-xs text-destructive">
              {error}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="border-t border-border bg-card p-3"
        >
          <div className="flex items-end gap-2">
            <Textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendMessage(input);
                }
              }}
              placeholder="Ask GE³S AI (e.g., Calculate Scope 2 emissions for 120 MWh electricity in Dubai 2024)..."
              rows={2}
              className="min-h-[48px] resize-none border-0 bg-muted/40 text-sm focus-visible:ring-1"
            />
            {loading ? (
              <Button
                type="button"
                variant="outline"
                onClick={stopStreaming}
                className="h-11 shrink-0 gap-1.5 px-4"
              >
                <Square className="size-3.5 fill-current" />
                Stop
              </Button>
            ) : (
              <Button
                type="submit"
                disabled={!input.trim()}
                className="h-11 shrink-0 gap-1.5 px-4"
              >
                <ArrowUp className="size-4" />
                Send
              </Button>
            )}
          </div>
        </form>
      </Card>
    </div>
  );
}
