"use client";

import { useState, useRef, useEffect } from "react";
import { ArrowUp, Loader2, RotateCcw, Sparkles } from "lucide-react";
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
import type { AgentSpec, ChatApiResponse, ChatTurn } from "@/lib/ge3s-types";
import { CHAT_STARTERS } from "@/lib/sample-presets";

interface ChatViewProps {
  agents: AgentSpec[];
  onRunComplete?: () => void;
}

export function ChatView({ agents, onRunComplete }: ChatViewProps) {
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [preferredAgent, setPreferredAgent] = useState<string>("auto");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns, loading]);

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    const userTurn: ChatTurn = { id: crypto.randomUUID(), role: "user", content: trimmed };
    const nextHistory = turns.map((t) => ({ role: t.role, content: t.content }));

    setTurns((prev) => [...prev, userTurn]);
    setInput("");
    setError(null);
    setLoading(true);

    try {
      const res = await fetch("/api/ge3s/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: trimmed,
          history: nextHistory,
          preferred_agent: preferredAgent === "auto" ? null : preferredAgent,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.error?.message || `Request failed (${res.status})`);
      }

      const payload = data as ChatApiResponse;
      const assistantTurn: ChatTurn = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: payload.reply,
        mode: payload.mode,
        routing_reasoning: payload.routing_reasoning,
        invoked_agent: payload.invoked_agent,
        tool_suite: payload.tool_suite,
        agent_run: payload.agent_run,
        total_tokens: payload.total_tokens,
        total_ai_credits: payload.total_ai_credits,
        total_latency_ms: payload.total_latency_ms,
        warnings: payload.warnings,
      };
      setTurns((prev) => [...prev, assistantTurn]);
      onRunComplete?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reach GE3S AI.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex h-[calc(100vh-11.5rem)] min-h-[540px] flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-foreground">GE³S AI Conversational Layer</h2>
          <p className="text-xs text-muted-foreground">
            Decoupled conversational assistant routing natural language to task-specific agents via
            server-side <span className="font-mono">X-API-Key</span>.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select
            value={preferredAgent}
            onValueChange={(val) => {
              if (val) setPreferredAgent(val);
            }}
          >
            <SelectTrigger className="w-64 bg-card text-xs">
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
          {turns.length > 0 && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setTurns([]);
                setError(null);
              }}
              className="gap-1.5 text-xs"
            >
              <RotateCcw className="size-3.5" />
              New chat
            </Button>
          )}
        </div>
      </div>

      <Card className="flex min-h-0 flex-1 flex-col overflow-hidden border-border/80 bg-card/60">
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {turns.length === 0 ? (
            <div className="mx-auto flex max-w-2xl flex-col items-center justify-center py-8 text-center">
              <div className="mb-3 flex size-11 items-center justify-center rounded-2xl bg-primary/10 text-primary ring-1 ring-primary/20">
                <Sparkles className="size-5" />
              </div>
              <h3 className="text-base font-semibold">Ask GE³S AI about emissions, ESG, or risk</h3>
              <p className="mt-1 max-w-md text-xs leading-relaxed text-muted-foreground">
                Describe an activity, disclosure, climate asset, or supplier scenario in plain
                English. GE³S AI extracts structured parameters, invokes the matching task agent,
                and returns verified outputs with token and credit telemetry.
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

          {loading && (
            <div className="flex items-center gap-2.5 text-xs text-muted-foreground">
              <Loader2 className="size-4 animate-spin text-primary" />
              Routing request and executing task-specific agent...
            </div>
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
            <Button
              type="submit"
              disabled={loading || !input.trim()}
              className="h-11 shrink-0 gap-1.5 px-4"
            >
              {loading ? <Loader2 className="size-4 animate-spin" /> : <ArrowUp className="size-4" />}
              Send
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
