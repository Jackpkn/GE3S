"use client";

import { useState } from "react";
import { CheckCircle2, Loader2, Play, ShieldAlert, Workflow } from "lucide-react";
import { JsonViewer } from "@/components/shared/json-viewer";
import { TelemetryPills } from "@/components/shared/telemetry-pills";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import type { SDMToGHGPipelineResponse } from "@/lib/ge3s-types";
import { PIPELINE_CLEAN_PRESET, PIPELINE_DIRTY_PRESET } from "@/lib/sample-presets";

interface PipelineViewProps {
  onRunComplete?: () => void;
}

export function PipelineView({ onRunComplete }: PipelineViewProps) {
  const [payloadText, setPayloadText] = useState(() =>
    JSON.stringify(PIPELINE_CLEAN_PRESET, null, 2),
  );
  const [result, setResult] = useState<SDMToGHGPipelineResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function runPipeline() {
    setError(null);
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(payloadText);
    } catch {
      setError("Input payload must be valid JSON.");
      return;
    }

    setLoading(true);
    try {
      const res = await fetch("/api/ge3s/pipelines/sdm-to-ghg", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(parsed),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.error?.message || `Pipeline error (${res.status})`);
      }
      setResult(data as SDMToGHGPipelineResponse);
      onRunComplete?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Pipeline execution failed.");
    } finally {
      setLoading(false);
    }
  }

  const narrativeTotal =
    result?.narrative && typeof result.narrative.total_tco2e === "number"
      ? result.narrative.total_tco2e
      : null;

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Workflow className="size-4 text-primary" />
                Gated SDM → GHG Multi-Agent Pipeline
              </CardTitle>
              <CardDescription className="mt-1 text-xs">
                LangGraph conditional workflow:{" "}
                <span className="font-mono">
                  Normalise → Validate → [Quality Gate] → EF Select → Report Narrative
                </span>
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setPayloadText(JSON.stringify(PIPELINE_CLEAN_PRESET, null, 2));
                  setResult(null);
                }}
                className="text-xs"
              >
                Load Clean Dataset
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setPayloadText(JSON.stringify(PIPELINE_DIRTY_PRESET, null, 2));
                  setResult(null);
                }}
                className="text-xs"
              >
                Load Dirty Dataset (Gate Test)
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <Textarea
            value={payloadText}
            onChange={(e) => setPayloadText(e.target.value)}
            rows={11}
            className="font-mono text-xs leading-relaxed"
          />
          <div className="flex justify-end">
            <Button onClick={runPipeline} disabled={loading} className="gap-1.5 px-5">
              {loading ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Play className="size-3.5 fill-current" />
              )}
              Run End-to-End Pipeline
            </Button>
          </div>
          {error && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-xs text-destructive">
              {error}
            </div>
          )}
        </CardContent>
      </Card>

      {result && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {result.status === "completed" ? (
                    <CheckCircle2 className="size-5 text-emerald-700" />
                  ) : (
                    <ShieldAlert className="size-5 text-amber-600" />
                  )}
                  <CardTitle className="text-base">
                    {result.status === "completed"
                      ? "Pipeline Completed — Report Layer Verified"
                      : "Blocked at SDM Validation Gate"}
                  </CardTitle>
                </div>
                {narrativeTotal !== null && (
                  <Badge className="font-mono text-xs">
                    {narrativeTotal.toLocaleString()} tCO₂e
                  </Badge>
                )}
              </div>
              <TelemetryPills
                tokens={result.total_tokens}
                aiCredits={result.total_ai_credits}
                latencyMs={result.total_latency_ms}
              />
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
                {result.stages.map((stage, idx) => (
                  <div
                    key={`${stage.run_id}-${idx}`}
                    className="rounded-xl border border-border bg-muted/35 p-3"
                  >
                    <p className="text-[11px] font-semibold tracking-wide text-primary uppercase">
                      {idx + 1}. {stage.stage.replace("_", " ")}
                    </p>
                    <p className="mt-0.5 truncate font-mono text-[11px] text-foreground">
                      {stage.agent_name}
                    </p>
                    <p className="mt-2 font-mono text-[11px] text-muted-foreground">
                      {stage.tokens} tok · {stage.ai_credits.toFixed(3)} cr ·{" "}
                      {Math.round(stage.latency_ms)}ms
                    </p>
                  </div>
                ))}
              </div>

              <div className="space-y-2.5">
                <JsonViewer title="1. SDM Normalisation Output" data={result.normalisation} />
                <JsonViewer
                  title="2. SDM Validation Verdict"
                  data={result.validation}
                  defaultOpen={result.status === "blocked_at_validation"}
                />
                {result.emission_factors.length > 0 && (
                  <JsonViewer
                    title={`3. GHG Emission Factor Matches (${result.emission_factors.length})`}
                    data={result.emission_factors}
                  />
                )}
                {result.narrative && (
                  <JsonViewer
                    title="4. Grounded GHG Report Narrative"
                    data={result.narrative}
                    defaultOpen
                  />
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
