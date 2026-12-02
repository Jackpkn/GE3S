"use client";

import { BarChart3, Bot, Workflow } from "lucide-react";
import { CreditsTelemetryView } from "@/components/telemetry/credits-telemetry-view";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AgentWorkbench } from "@/components/workbench/agent-workbench";
import { PipelineView } from "@/components/workbench/pipeline-view";
import type {
  AgentSpec,
  CreditEstimatesResponse,
  RunAuditRecord,
} from "@/lib/ge3s-types";

interface DeveloperConsoleProps {
  agents: AgentSpec[];
  credits: CreditEstimatesResponse | null;
  runs: RunAuditRecord[];
  onRefresh: () => void;
  refreshing: boolean;
}

export function DeveloperConsole({
  agents,
  credits,
  runs,
  onRefresh,
  refreshing,
}: DeveloperConsoleProps) {
  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Developer Console</h2>
        <p className="text-xs text-muted-foreground">
          Direct agent runner, batch data pipeline verification, and AI credit audit telemetry.
        </p>
      </div>

      <Tabs defaultValue="agents" className="space-y-5">
        <TabsList className="h-9 bg-muted p-1">
          <TabsTrigger value="agents" className="gap-1.5 px-3 text-xs">
            <Bot className="size-3.5" />
            Agents ({agents.length || 10})
          </TabsTrigger>
          <TabsTrigger value="pipeline" className="gap-1.5 px-3 text-xs">
            <Workflow className="size-3.5" />
            Data Pipeline
          </TabsTrigger>
          <TabsTrigger value="telemetry" className="gap-1.5 px-3 text-xs">
            <BarChart3 className="size-3.5" />
            Usage & Audit
          </TabsTrigger>
        </TabsList>

        <TabsContent value="agents">
          <AgentWorkbench agents={agents} onRunComplete={onRefresh} />
        </TabsContent>

        <TabsContent value="pipeline">
          <PipelineView onRunComplete={onRefresh} />
        </TabsContent>

        <TabsContent value="telemetry">
          <CreditsTelemetryView
            credits={credits}
            runs={runs}
            onRefresh={onRefresh}
            refreshing={refreshing}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
