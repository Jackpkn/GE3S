"use client";

import { useState, useMemo } from "react";
import { AlertTriangle, Loader2, Play, RotateCcw } from "lucide-react";
import { JsonViewer } from "@/components/shared/json-viewer";
import { TelemetryPills } from "@/components/shared/telemetry-pills";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import type { AgentSpec, RunEnvelope } from "@/lib/ge3s-types";
import { AGENT_SAMPLE_PAYLOADS } from "@/lib/sample-presets";

interface AgentWorkbenchProps {
  agents: AgentSpec[];
  onRunComplete?: () => void;
}

const PRIORITY_STYLE: Record<AgentSpec["priority"], string> = {
  High: "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300",
  Medium: "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
  Low: "border-border bg-muted text-muted-foreground",
};

export function AgentWorkbench({ agents, onRunComplete }: AgentWorkbenchProps) {
  const [selectedName, setSelectedName] = useState<string>(
    agents[0]?.name || "ghg.emission_factor_selector",
  );
  const [payloadText, setPayloadText] = useState<string>(() =>
    JSON.stringify(AGENT_SAMPLE_PAYLOADS[agents[0]?.name || "ghg.emission_factor_selector"] ?? {}, null, 2),
  );
  const [result, setResult] = useState<RunEnvelope | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const grouped = useMemo(() => {
    const map = new Map<string, AgentSpec[]>();
    for (const agent of agents) {
      const existing = map.get(agent.tool_suite) ?? [];
      existing.push(agent);
      map.set(agent.tool_suite, existing);
    }
    return Array.from(map.entries());
  }, [agents]);

  const activeAgent = agents.find((a) => a.name === selectedName) ?? agents[0];

  function selectAgent(name: string) {
    setSelectedName(name);
    setPayloadText(JSON.stringify(AGENT_SAMPLE_PAYLOADS[name] ?? {}, null, 2));
    setResult(null);
    setError(null);
  }

  async function handleRun() {
    if (!activeAgent || loading) return;
    setError(null);

    let parsedPayload: Record<string, unknown>;
    try {
      parsedPayload = JSON.parse(payloadText);
    } catch {
      setError("Payload must be valid JSON before invoking the agent.");
      return;
    }

    setLoading(true);
    try {
      const res = await fetch(`/api/ge3s/agents/${encodeURIComponent(activeAgent.name)}/invoke`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ payload: parsedPayload }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.error?.message || `Agent invocation failed (${res.status})`);
      }
      setResult(data as RunEnvelope);
      onRunComplete?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invocation failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      <Card className="lg:col-span-4">
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-semibold">
            Registered Agents ({agents.length})
          </CardTitle>
          <CardDescription className="text-xs">
            Auto-discovered live from <span className="font-mono">/api/v1/agents</span>
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {grouped.map(([tool, items]) => (
            <div key={tool} className="space-y-1.5">
              <p className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                {tool}
              </p>
              <div className="space-y-1">
                {items.map((agent) => {
                  const selected = agent.name === activeAgent?.name;
                  return (
                    <button
                      key={agent.name}
                      type="button"
                      onClick={() => selectAgent(agent.name)}
                      className={`w-full rounded-lg border px-3 py-2 text-left transition-all ${
                        selected
                          ? "border-primary/40 bg-primary/8 text-primary shadow-2xs"
                          : "border-transparent bg-muted/40 hover:border-border hover:bg-muted/80"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono text-xs font-medium">{agent.name}</span>
                        <Badge variant="outline" className={`text-[10px] ${PRIORITY_STYLE[agent.priority]}`}>
                          {agent.priority}
                        </Badge>
                      </div>
                      <p className="mt-0.5 line-clamp-1 text-[11px] text-muted-foreground">
                        {agent.phase} · {agent.description}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <div className="space-y-4 lg:col-span-8">
        {activeAgent && (
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <CardTitle className="font-mono text-base">{activeAgent.name}</CardTitle>
                  <CardDescription className="mt-1 text-xs">
                    {activeAgent.description}
                  </CardDescription>
                </div>
                <div className="flex items-center gap-1.5">
                  <Badge variant="secondary" className="text-xs">
                    {activeAgent.tool_suite}
                  </Badge>
                  <Badge variant="outline" className="text-xs">
                    {activeAgent.phase}
                  </Badge>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-muted-foreground">
                  Input Payload (JSON)
                </span>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    setPayloadText(
                      JSON.stringify(AGENT_SAMPLE_PAYLOADS[activeAgent.name] ?? {}, null, 2),
                    )
                  }
                  className="h-7 gap-1 text-xs text-muted-foreground"
                >
                  <RotateCcw className="size-3" />
                  Reset sample
                </Button>
              </div>
              <Textarea
                value={payloadText}
                onChange={(e) => setPayloadText(e.target.value)}
                rows={12}
                className="font-mono text-xs leading-relaxed"
              />
              <div className="flex items-center justify-between gap-2">
                <JsonViewer title="Inspect Agent Input Schema" data={activeAgent.input_schema} />
                <Button onClick={handleRun} disabled={loading} className="gap-1.5 px-5">
                  {loading ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <Play className="size-3.5 fill-current" />
                  )}
                  Run Agent
                </Button>
              </div>

              {error && (
                <div className="rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-xs text-destructive">
                  {error}
                </div>
              )}
            </CardContent>
          </Card>
        )}

        {result && (
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-semibold">Execution Output</CardTitle>
              <TelemetryPills
                agentName={result.agent_name}
                toolSuite={result.tool_suite}
                tokens={result.telemetry.usage.total_tokens}
                aiCredits={result.telemetry.ai_credits}
                latencyMs={result.telemetry.latency_ms}
                piiRedactions={result.telemetry.pii_redactions}
                warningsCount={result.warnings.length}
              />
            </CardHeader>
            <CardContent className="space-y-3">
              {result.warnings.length > 0 && (
                <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300">
                  <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-600" />
                  <ul className="space-y-0.5">
                    {result.warnings.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}
              <JsonViewer title="Verified Agent JSON Result" data={result.output} defaultOpen />
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
