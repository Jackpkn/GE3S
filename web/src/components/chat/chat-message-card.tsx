"use client";

import { AlertTriangle, Leaf, Loader2, User } from "lucide-react";
import { JsonViewer } from "@/components/shared/json-viewer";
import { MarkdownProse } from "@/components/shared/markdown-prose";
import { TelemetryPills } from "@/components/shared/telemetry-pills";
import type { ChatTurn } from "@/lib/ge3s-types";

interface ChatMessageCardProps {
  turn: ChatTurn;
}

export function ChatMessageCard({ turn }: ChatMessageCardProps) {
  const isUser = turn.role === "user";

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="flex max-w-[82%] items-start gap-2.5">
          <div className="rounded-2xl rounded-tr-sm bg-primary px-4 py-3 text-sm leading-relaxed text-primary-foreground shadow-xs">
            {turn.content}
          </div>
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full border border-border bg-card text-muted-foreground">
            <User className="size-4" />
          </div>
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
  const piiTotal = runs.reduce((acc, r) => acc + (r.telemetry?.pii_redactions ?? 0), 0);

  return (
    <div className="flex items-start gap-3">
      <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/12 text-primary ring-1 ring-primary/20">
        <Leaf className="size-4" />
      </div>
      <div className="min-w-0 flex-1 space-y-2.5 rounded-2xl rounded-tl-sm border border-border bg-card p-4 shadow-xs">
        {turn.streaming && turn.statusText && (
          <div className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/5 px-2.5 py-1 text-xs font-medium text-primary">
            <Loader2 className="size-3.5 animate-spin" />
            <span>{turn.statusText}</span>
          </div>
        )}

        {turn.content ? (
          <div>
            <MarkdownProse content={turn.content} />
            {turn.streaming && (
              <span
                aria-label="Streaming response"
                className="mt-1 inline-block h-4 w-1.5 animate-pulse rounded-xs bg-primary align-middle"
              />
            )}
          </div>
        ) : (
          turn.streaming &&
          !turn.statusText && (
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Loader2 className="size-3.5 animate-spin text-primary" />
              Connecting to GE³S AI...
            </div>
          )
        )}

        {(runs.length > 0 || turn.invoked_agent || typeof turn.total_tokens === "number") && (
          <div className="pt-1">
            <TelemetryPills
              agentName={turn.invoked_agent ?? runs[0]?.agent_name}
              toolSuite={turn.tool_suite ?? runs[0]?.tool_suite}
              agentRunsCount={runs.length}
              schemaRepairs={turn.schema_repairs}
              threadCompacted={turn.thread_compacted}
              tokens={turn.total_tokens}
              cacheReadTokens={turn.cache_read_tokens}
              memoriesUsed={turn.memories_used}
              aiCredits={turn.total_ai_credits}
              latencyMs={turn.total_latency_ms}
              piiRedactions={piiTotal}
              warningsCount={turn.warnings?.length ?? 0}
            />
          </div>
        )}

        {turn.warnings && turn.warnings.length > 0 && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-600" />
            <ul className="space-y-0.5">
              {turn.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        {runs.length > 0 && (
          <div className="space-y-2">
            {runs.map((run) => (
              <JsonViewer
                key={run.run_id}
                title={`Task Agent Output (${run.agent_name} · ${run.tool_suite})`}
                data={run.output}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
