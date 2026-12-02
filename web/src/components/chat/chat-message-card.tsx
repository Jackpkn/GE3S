"use client";

import { useState } from "react";
import { AlertTriangle, Check, ChevronDown, Copy, Database, Leaf, Loader2 } from "lucide-react";
import { JsonViewer } from "@/components/shared/json-viewer";
import { MarkdownProse } from "@/components/shared/markdown-prose";
import type { ChatTurn } from "@/lib/ge3s-types";

interface ChatMessageCardProps {
  turn: ChatTurn;
}

function humanizeStatus(raw?: string): string {
  if (!raw) return "Thinking...";
  const lower = raw.toLowerCase();
  if (lower.includes("analysing") || lower.includes("planning") || lower.includes("connecting")) {
    return "Understanding your request...";
  }
  if (lower.includes("auto-repaired")) {
    return "Verifying structured inputs...";
  }
  if (lower.includes("parallel")) {
    return "Running sustainability analyses...";
  }
  if (lower.includes("running ")) {
    const clean = raw
      .replace(/^Running\s+/i, "")
      .replace(/\.\.\.$/, "")
      .split(".")
      .pop()
      ?.replaceAll("_", " ");
    return clean ? `Running ${clean}...` : "Running analysis...";
  }
  if (lower.includes("synthesizing") || lower.includes("streaming") || lower.includes("drafting")) {
    return "Writing response...";
  }
  return raw;
}

function formatAgentTitle(agentName: string): string {
  const part = agentName.split(".")[1] ?? agentName;
  return part.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function ChatMessageCard({ turn }: ChatMessageCardProps) {
  const [copied, setCopied] = useState(false);
  const [showData, setShowData] = useState(false);

  if (turn.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[78%] rounded-3xl bg-secondary px-4.5 py-3 text-[15px] leading-relaxed text-foreground">
          {turn.content}
        </div>
      </div>
    );
  }

  const runs =
    turn.agent_runs && turn.agent_runs.length > 0
      ? turn.agent_runs
      : turn.agent_run
        ? [turn.agent_run]
        : [];

  const uniqueSuites = Array.from(
    new Set(
      runs.length > 0
        ? runs.map((r) => r.tool_suite)
        : turn.tool_suite
          ? [turn.tool_suite]
          : [],
    ),
  );

  async function handleCopyReply() {
    if (!turn.content) return;
    await navigator.clipboard.writeText(turn.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  }

  return (
    <div className="group flex items-start gap-3.5">
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
        <Leaf className="size-3.5" />
      </div>

      <div className="min-w-0 flex-1 space-y-3">
        {turn.streaming && !turn.content && (
          <div className="inline-flex items-center gap-2 py-1 text-sm text-muted-foreground">
            <Loader2 className="size-3.5 animate-spin text-primary" />
            <span>{humanizeStatus(turn.statusText)}</span>
          </div>
        )}

        {turn.content && (
          <div>
            <MarkdownProse content={turn.content} />
            {turn.streaming && (
              <span
                aria-label="Generating response"
                className="mt-1 inline-block h-4 w-1.5 animate-pulse rounded-xs bg-primary/70 align-middle"
              />
            )}
          </div>
        )}

        {turn.warnings && turn.warnings.length > 0 && !turn.streaming && (
          <div className="flex items-start gap-2 rounded-xl border border-amber-200/80 bg-amber-50/60 px-3 py-2 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-600" />
            <ul className="space-y-0.5">
              {turn.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        {!turn.streaming && turn.content && (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
            <div className="flex flex-wrap items-center gap-1.5">
              {uniqueSuites.map((suite) => (
                <span
                  key={suite}
                  className="rounded-full bg-secondary/80 px-2.5 py-0.5 text-[11px] font-medium text-secondary-foreground"
                >
                  {suite}
                </span>
              ))}

              {runs.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowData((prev) => !prev)}
                  className="inline-flex items-center gap-1 rounded-full border border-border/80 bg-card px-2.5 py-0.5 text-[11px] font-medium text-muted-foreground transition-colors hover:border-primary/35 hover:text-foreground"
                >
                  <Database className="size-3" />
                  <span>Verified data{runs.length > 1 ? ` (${runs.length})` : ""}</span>
                  <ChevronDown
                    className={`size-3 transition-transform ${showData ? "rotate-180" : ""}`}
                  />
                </button>
              )}
            </div>

            <div className="flex items-center gap-2 text-[11px] text-muted-foreground/75">
              {typeof turn.total_latency_ms === "number" && (
                <span>
                  {turn.total_latency_ms < 1000
                    ? `${Math.round(turn.total_latency_ms)}ms`
                    : `${(turn.total_latency_ms / 1000).toFixed(1)}s`}
                </span>
              )}
              {typeof turn.total_ai_credits === "number" && turn.total_ai_credits > 0 && (
                <span>· {turn.total_ai_credits.toFixed(2)} cr</span>
              )}
              <button
                type="button"
                onClick={handleCopyReply}
                className="inline-flex items-center gap-1 rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                title="Copy response"
                aria-label="Copy response"
              >
                {copied ? (
                  <Check className="size-3.5 text-emerald-700" />
                ) : (
                  <Copy className="size-3.5" />
                )}
              </button>
            </div>
          </div>
        )}

        {showData && runs.length > 0 && (
          <div className="space-y-2 pt-1">
            {runs.map((run) => (
              <JsonViewer
                key={run.run_id}
                title={`${run.tool_suite} · ${formatAgentTitle(run.agent_name)}`}
                data={run.output}
                defaultOpen={runs.length === 1}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
