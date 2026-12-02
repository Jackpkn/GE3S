"use client";

import { useState } from "react";
import { AlertTriangle, Check, ChevronDown, Copy, Database, Loader2 } from "lucide-react";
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
    return "Thinking...";
  }
  if (lower.includes("auto-repaired")) {
    return "Verifying inputs...";
  }
  if (lower.includes("parallel")) {
    return "Running analyses...";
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
        <div className="max-w-[76%] rounded-[22px] bg-secondary px-4.5 py-2.5 text-[15px] leading-relaxed text-secondary-foreground">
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
    <div className="space-y-3">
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
        <div className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-500" />
          <ul className="space-y-0.5">
            {turn.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {!turn.streaming && turn.content && (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-muted-foreground">
          <button
            type="button"
            onClick={handleCopyReply}
            className="inline-flex size-7 items-center justify-center rounded-lg transition-colors hover:bg-muted hover:text-foreground"
            title="Copy response"
            aria-label="Copy response"
          >
            {copied ? <Check className="size-3.5 text-primary" /> : <Copy className="size-3.5" />}
          </button>

          {runs.length > 0 && (
            <button
              type="button"
              onClick={() => setShowData((prev) => !prev)}
              className="inline-flex h-7 items-center gap-1.5 rounded-lg px-2 text-xs transition-colors hover:bg-muted hover:text-foreground"
            >
              <Database className="size-3.5" />
              <span>Verified data{runs.length > 1 ? ` (${runs.length})` : ""}</span>
              <ChevronDown
                className={`size-3 transition-transform ${showData ? "rotate-180" : ""}`}
              />
            </button>
          )}

          {uniqueSuites.length > 0 && (
            <span className="px-1.5 text-[11px] text-muted-foreground/70">
              {uniqueSuites.join(" · ")}
            </span>
          )}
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
  );
}
