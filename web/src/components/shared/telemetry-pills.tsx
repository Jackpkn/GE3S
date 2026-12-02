"use client";

import {
  Brain,
  Clock,
  Coins,
  Cpu,
  Layers,
  ShieldAlert,
  ShieldCheck,
  Wrench,
  Zap,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface TelemetryPillsProps {
  agentName?: string | null;
  toolSuite?: string | null;
  agentRunsCount?: number;
  schemaRepairs?: number;
  threadCompacted?: boolean;
  tokens?: number;
  cacheReadTokens?: number;
  memoriesUsed?: number;
  aiCredits?: number;
  latencyMs?: number;
  piiRedactions?: number;
  warningsCount?: number;
}

export function TelemetryPills({
  agentName,
  toolSuite,
  agentRunsCount = 0,
  schemaRepairs = 0,
  threadCompacted = false,
  tokens,
  cacheReadTokens,
  memoriesUsed,
  aiCredits,
  latencyMs,
  piiRedactions,
  warningsCount = 0,
}: TelemetryPillsProps) {
  return (
    <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
      {agentRunsCount > 1 ? (
        <Badge
          variant="secondary"
          className="gap-1 bg-primary/12 text-primary hover:bg-primary/15"
        >
          <Cpu className="size-3" />
          {agentRunsCount} agents parallel
        </Badge>
      ) : (
        agentName && (
          <Badge
            variant="secondary"
            className="gap-1 bg-primary/10 text-primary hover:bg-primary/15"
          >
            <Cpu className="size-3" />
            {agentName}
          </Badge>
        )
      )}
      {toolSuite && agentRunsCount <= 1 && (
        <Badge variant="outline" className="font-sans text-[11px] font-medium">
          {toolSuite}
        </Badge>
      )}
      {schemaRepairs > 0 && (
        <Badge
          variant="outline"
          className="gap-1 border-sky-500/30 bg-sky-500/10 text-sky-700 dark:text-sky-300"
        >
          <Wrench className="size-3" />
          {schemaRepairs} schema repaired
        </Badge>
      )}
      {threadCompacted && (
        <Badge variant="outline" className="gap-1 border-border bg-muted/60 text-muted-foreground">
          <Layers className="size-3" />
          compacted ctx
        </Badge>
      )}
      {typeof tokens === "number" && (
        <Badge variant="outline" className="gap-1 text-muted-foreground">
          {tokens.toLocaleString()} tok
        </Badge>
      )}
      {typeof cacheReadTokens === "number" && cacheReadTokens > 0 && (
        <Badge
          variant="outline"
          className="gap-1 border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
        >
          <Zap className="size-3" />
          {cacheReadTokens.toLocaleString()} cached
        </Badge>
      )}
      {typeof memoriesUsed === "number" && memoriesUsed > 0 && (
        <Badge
          variant="outline"
          className="gap-1 border-teal-500/30 bg-teal-500/10 text-teal-700 dark:text-teal-300"
        >
          <Brain className="size-3" />
          {memoriesUsed} mem
        </Badge>
      )}
      {typeof aiCredits === "number" && (
        <Badge variant="outline" className="gap-1 text-muted-foreground">
          <Coins className="size-3 text-primary" />
          {aiCredits.toFixed(3)} cr
        </Badge>
      )}
      {typeof latencyMs === "number" && (
        <Badge variant="outline" className="gap-1 text-muted-foreground">
          <Clock className="size-3" />
          {latencyMs < 1000 ? `${Math.round(latencyMs)}ms` : `${(latencyMs / 1000).toFixed(2)}s`}
        </Badge>
      )}
      {typeof piiRedactions === "number" && piiRedactions > 0 && (
        <Badge
          variant="outline"
          className="gap-1 border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300"
        >
          <ShieldCheck className="size-3" />
          {piiRedactions} PII scrubbed
        </Badge>
      )}
      {warningsCount > 0 && (
        <Badge
          variant="outline"
          className="gap-1 border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300"
        >
          <ShieldAlert className="size-3" />
          {warningsCount} warning{warningsCount > 1 ? "s" : ""}
        </Badge>
      )}
    </div>
  );
}
