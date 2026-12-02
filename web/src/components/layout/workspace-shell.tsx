"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChart3, Bot, MessageSquare, Workflow } from "lucide-react";
import { ChatView } from "@/components/chat/chat-view";
import { TopNav } from "@/components/layout/top-nav";
import { CreditsTelemetryView } from "@/components/telemetry/credits-telemetry-view";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AgentWorkbench } from "@/components/workbench/agent-workbench";
import { PipelineView } from "@/components/workbench/pipeline-view";
import type {
  AgentSpec,
  CreditEstimatesResponse,
  HealthStatus,
  RunAuditRecord,
} from "@/lib/ge3s-types";

export function WorkspaceShell() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [agents, setAgents] = useState<AgentSpec[]>([]);
  const [credits, setCredits] = useState<CreditEstimatesResponse | null>(null);
  const [runs, setRuns] = useState<RunAuditRecord[]>([]);
  const [offline, setOffline] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [activeTab, setActiveTab] = useState("chat");

  const fetchLiveSnapshot = useCallback(async () => {
    const [hRes, aRes, cRes, rRes] = await Promise.all([
      fetch("/api/ge3s/health"),
      fetch("/api/ge3s/agents"),
      fetch("/api/ge3s/credits"),
      fetch("/api/ge3s/runs?limit=25"),
    ]);

    if (!hRes.ok) {
      return { ok: false as const };
    }

    const nextHealth = (await hRes.json()) as HealthStatus;
    const nextAgents = aRes.ok
      ? (((await aRes.json()) as { agents: AgentSpec[] }).agents ?? [])
      : null;
    const nextCredits = cRes.ok ? ((await cRes.json()) as CreditEstimatesResponse) : null;
    const nextRuns = rRes.ok
      ? (((await rRes.json()) as { runs: RunAuditRecord[] }).runs ?? [])
      : null;
    return {
      ok: true as const,
      health: nextHealth,
      agents: nextAgents,
      credits: nextCredits,
      runs: nextRuns,
    };
  }, []);

  const loadLiveState = useCallback(async () => {
    setRefreshing(true);
    try {
      const snap = await fetchLiveSnapshot();
      if (!snap.ok) {
        setOffline(true);
        return;
      }
      setOffline(false);
      setHealth(snap.health);
      if (snap.agents) setAgents(snap.agents);
      if (snap.credits) setCredits(snap.credits);
      if (snap.runs) setRuns(snap.runs);
    } catch {
      setOffline(true);
    } finally {
      setRefreshing(false);
    }
  }, [fetchLiveSnapshot]);

  useEffect(() => {
    let cancelled = false;
    fetchLiveSnapshot()
      .then((snap) => {
        if (cancelled) return;
        if (!snap.ok) {
          setOffline(true);
          return;
        }
        setOffline(false);
        setHealth(snap.health);
        if (snap.agents) setAgents(snap.agents);
        if (snap.credits) setCredits(snap.credits);
        if (snap.runs) setRuns(snap.runs);
      })
      .catch(() => {
        if (!cancelled) setOffline(true);
      });
    return () => {
      cancelled = true;
    };
  }, [fetchLiveSnapshot]);

  return (
    <div className="flex min-h-screen flex-col">
      <TopNav
        health={health}
        offline={offline}
        onRefresh={loadLiveState}
        refreshing={refreshing}
      />

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 sm:px-6">
        {offline && (
          <div className="mb-4 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            FastAPI backend is not reachable at the configured URL. Start it in the repo root with{" "}
            <code className="rounded bg-amber-100 px-1.5 py-0.5 font-mono">
              uv run ge3s-agents
            </code>{" "}
            and click refresh.
          </div>
        )}

        <Tabs
          value={activeTab}
          onValueChange={(v) => {
            if (typeof v === "string") setActiveTab(v);
          }}
          className="space-y-4"
        >
          <TabsList className="h-10 bg-secondary/70 p-1">
            <TabsTrigger value="chat" className="gap-1.5 px-3 text-xs">
              <MessageSquare className="size-3.5" />
              GE³S AI Chat
            </TabsTrigger>
            <TabsTrigger value="workbench" className="gap-1.5 px-3 text-xs">
              <Bot className="size-3.5" />
              Agents ({agents.length || 10})
            </TabsTrigger>
            <TabsTrigger value="pipeline" className="gap-1.5 px-3 text-xs">
              <Workflow className="size-3.5" />
              SDM → GHG Pipeline
            </TabsTrigger>
            <TabsTrigger value="telemetry" className="gap-1.5 px-3 text-xs">
              <BarChart3 className="size-3.5" />
              Credits & Audit
            </TabsTrigger>
          </TabsList>

          <TabsContent value="chat">
            <ChatView agents={agents} onRunComplete={loadLiveState} />
          </TabsContent>

          <TabsContent value="workbench">
            <AgentWorkbench agents={agents} onRunComplete={loadLiveState} />
          </TabsContent>

          <TabsContent value="pipeline">
            <PipelineView onRunComplete={loadLiveState} />
          </TabsContent>

          <TabsContent value="telemetry">
            <CreditsTelemetryView
              credits={credits}
              runs={runs}
              onRefresh={loadLiveState}
              refreshing={refreshing}
            />
          </TabsContent>
        </Tabs>
      </main>
    </div>
  );
}
