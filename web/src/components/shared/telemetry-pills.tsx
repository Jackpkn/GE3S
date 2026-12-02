"use client";

import { Brain, Clock, Coins, Cpu, ShieldAlert, ShieldCheck, Zap } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface TelemetryPillsProps {
  agentName?: string | null;
  toolSuite?: string | null;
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
      {agentName && (
        <Badge
          variant="secondary"
          className="gap-1 bg-primary/10 text-primary hover:bg-primary/15"
        >
          <Cpu className="size-3" />
          {agentName}
        </Badge>
      )}
      {toolSuite && (
        <Badge variant="outline" className="font-sans text-[11px] font-medium">
          {toolSuite}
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
          className="gap-1 border-emerald-200 bg-emerald-50/70 text-emerald-800"
        >
          <Zap className="size-3" />
          {cacheReadTokens.toLocaleString()} cached
        </Badge>
      )}
      {typeof memoriesUsed === "number" && memoriesUsed > 0 && (
        <Badge variant="outline" className="gap-1 border-teal-200 bg-teal-50/70 text-teal-800">
          <Brain className="size-3" />
          {memoriesUsed} mem
        </Badge>
      )}
      {typeof aiCredits === "number" && (
        <Badge variant="outline" className="gap-1 text-muted-foreground">
          <Coins className="size-3 text-emerald-700" />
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
        <Badge variant="outline" className="gap-1 border-amber-300 bg-amber-50 text-amber-800">
          <ShieldCheck className="size-3" />
          {piiRedactions} PII scrubbed
        </Badge>
      )}
      {warningsCount > 0 && (
        <Badge variant="outline" className="gap-1 border-amber-300 bg-amber-50 text-amber-800">
          <ShieldAlert className="size-3" />
          {warningsCount} warning{warningsCount > 1 ? "s" : ""}
        </Badge>
      )}
    </div>
  );
}
