"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Activity, Coins, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { CreditEstimatesResponse, RunAuditRecord } from "@/lib/ge3s-types";

interface CreditsTelemetryViewProps {
  credits: CreditEstimatesResponse | null;
  runs: RunAuditRecord[];
  onRefresh: () => void;
  refreshing: boolean;
}

export function CreditsTelemetryView({
  credits,
  runs,
  onRefresh,
  refreshing,
}: CreditsTelemetryViewProps) {
  const chartData =
    credits?.tier_allocations.map((t) => ({
      tier: t.tier,
      projected: Math.round(t.total_monthly_credits),
      allowance: t.recommended_credit_allowance,
    })) ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">AI Credit Pricing & Audit Telemetry</h2>
          <p className="text-xs text-muted-foreground">
            Starter / Professional / Enterprise monthly credit allowances blended with live observed
            agent runs.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={onRefresh} disabled={refreshing} className="gap-1.5 text-xs">
          <RefreshCw className={`size-3.5 ${refreshing ? "animate-spin" : ""}`} />
          Refresh telemetry
        </Button>
      </div>

      {credits && (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {credits.tier_allocations.map((tier) => (
              <Card key={tier.tier}>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between">
                    <CardTitle className="text-sm font-semibold">{tier.tier} Tier</CardTitle>
                    <Coins className="size-4 text-primary" />
                  </div>
                  <CardDescription className="text-xs">
                    Recommended allowance (+25% buffer)
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <p className="font-mono text-2xl font-bold text-primary">
                    {tier.recommended_credit_allowance.toLocaleString()}{" "}
                    <span className="text-xs font-normal text-muted-foreground">credits/mo</span>
                  </p>
                  <p className="mt-1 font-mono text-xs text-muted-foreground">
                    Expected: {tier.total_monthly_credits.toLocaleString()} cr · ~$
                    {tier.est_monthly_llm_cost_usd.toFixed(2)}/mo LLM cost
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">
                Monthly AI Credit Projection by Client Tier
              </CardTitle>
              <CardDescription className="text-xs">
                1 AI Credit = ${credits.usd_per_ai_credit.toFixed(3)} USD raw inference baseline
              </CardDescription>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="tier" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar
                    dataKey="projected"
                    name="Expected Credits"
                    fill="var(--chart-2)"
                    radius={[6, 6, 0, 0]}
                  />
                  <Bar
                    dataKey="allowance"
                    name="Recommended Allowance"
                    fill="var(--chart-1)"
                    radius={[6, 6, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-semibold">
                Per-Agent Token & Credit Footprint ({credits.agent_profiles.length} Agents)
              </CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-muted-foreground">
                    <th className="py-2 pr-3 font-medium">Agent</th>
                    <th className="py-2 pr-3 font-medium">Tool</th>
                    <th className="py-2 pr-3 font-medium">Source</th>
                    <th className="py-2 pr-3 text-right font-medium">Avg In / Out</th>
                    <th className="py-2 text-right font-medium">Credits / Run</th>
                  </tr>
                </thead>
                <tbody>
                  {credits.agent_profiles.map((p) => (
                    <tr key={p.agent_name} className="border-b border-border/50 last:border-0">
                      <td className="py-2 pr-3 font-mono font-medium">{p.agent_name}</td>
                      <td className="py-2 pr-3 text-muted-foreground">{p.tool_suite}</td>
                      <td className="py-2 pr-3">
                        <Badge
                          variant={p.source === "observed" ? "default" : "secondary"}
                          className="text-[10px]"
                        >
                          {p.source === "observed" ? `observed (${p.observed_runs})` : "baseline"}
                        </Badge>
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-muted-foreground">
                        {Math.round(p.avg_input_tokens)} / {Math.round(p.avg_output_tokens)}
                      </td>
                      <td className="py-2 text-right font-mono font-medium text-primary">
                        {p.est_credits_per_run.toFixed(3)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      )}

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-sm font-semibold">
            <Activity className="size-4 text-primary" />
            Recent Execution Audit Log ({runs.length})
          </CardTitle>
          <CardDescription className="text-xs">
            Scrubbed telemetry persisted by the LangGraph orchestrator (no raw PII stored)
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {runs.length === 0 ? (
            <p className="py-4 text-xs text-muted-foreground">
              No runs recorded yet. Invoke an agent or ask GE³S AI in the Chat tab to populate live
              audit records.
            </p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="py-2 pr-3 font-medium">Agent</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 pr-3 font-medium">Model</th>
                  <th className="py-2 pr-3 text-right font-medium">Tokens</th>
                  <th className="py-2 pr-3 text-right font-medium">Credits</th>
                  <th className="py-2 text-right font-medium">Latency</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.run_id} className="border-b border-border/50 last:border-0">
                    <td className="py-2 pr-3 font-mono font-medium">{r.agent_name}</td>
                    <td className="py-2 pr-3">
                      <Badge
                        variant={r.status === "succeeded" ? "secondary" : "destructive"}
                        className="text-[10px]"
                      >
                        {r.status}
                      </Badge>
                    </td>
                    <td className="py-2 pr-3 font-mono text-[11px] text-muted-foreground">
                      {r.model_id}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono">
                      {(r.input_tokens + r.output_tokens).toLocaleString()}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono text-primary">
                      {r.ai_credits.toFixed(3)}
                    </td>
                    <td className="py-2 text-right font-mono text-muted-foreground">
                      {Math.round(r.latency_ms)}ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
