"use client";

import { Menu, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { HealthStatus, WorkspaceSection } from "@/lib/ge3s-types";

interface TopNavProps {
  activeSection: WorkspaceSection;
  health: HealthStatus | null;
  offline: boolean;
  onRefresh: () => void;
  refreshing: boolean;
  onOpenMobileSidebar: () => void;
}

const SECTION_TITLE: Record<WorkspaceSection, { title: string; subtitle: string }> = {
  chat: {
    title: "GE³S AI Conversational Layer",
    subtitle: "Prefix-cached routing · SSE streaming · Cross-thread sustainability memory",
  },
  workbench: {
    title: "Domain Agents Workbench",
    subtitle: "Inspect JSON schemas and run any of the 10 specialized agents directly",
  },
  pipeline: {
    title: "SDM → GHG End-to-End Pipeline",
    subtitle: "LangGraph gated workflow: normalise → validate → match EFs → grounded narrative",
  },
  telemetry: {
    title: "AI Credits & Run Audit",
    subtitle: "Starter / Professional / Enterprise credit sizing blended with live SQLite runs",
  },
  memory: {
    title: "Organization Memory Store",
    subtitle: "CoALA semantic, preference, and episodic memory indexed with SQLite FTS5",
  },
};

export function TopNav({
  activeSection,
  health,
  offline,
  onRefresh,
  refreshing,
  onOpenMobileSidebar,
}: TopNavProps) {
  const heading = SECTION_TITLE[activeSection];

  return (
    <header className="sticky top-0 z-20 border-b border-border/80 bg-card/90 backdrop-blur-md">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-2.5">
          <Button
            variant="ghost"
            size="sm"
            onClick={onOpenMobileSidebar}
            className="size-8 p-0 text-muted-foreground lg:hidden"
            aria-label="Open navigation sidebar"
          >
            <Menu className="size-4" />
          </Button>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-foreground sm:text-base">
              {heading.title}
            </h1>
            <p className="hidden text-[11px] text-muted-foreground sm:block">{heading.subtitle}</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {offline || !health ? (
            <Badge
              variant="outline"
              className="gap-1.5 border-amber-300 bg-amber-50 font-mono text-[11px] text-amber-800"
            >
              <span className="size-2 rounded-full bg-amber-500" />
              Backend Offline
            </Badge>
          ) : (
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge
                variant="outline"
                className="gap-1.5 border-emerald-200 bg-emerald-50/80 font-mono text-[11px] text-emerald-800"
              >
                <span className="size-2 rounded-full bg-emerald-600" />
                {health.llm_provider} · {health.registered_agents} agents
              </Badge>
              <Badge
                variant="outline"
                className="hidden font-mono text-[11px] text-muted-foreground xl:inline-flex"
              >
                {health.standard_model}
              </Badge>
            </div>
          )}

          <Button
            variant="ghost"
            size="sm"
            onClick={onRefresh}
            disabled={refreshing}
            className="size-8 p-0 text-muted-foreground"
            title="Refresh live service status"
          >
            <RefreshCw className={`size-3.5 ${refreshing ? "animate-spin" : ""}`} />
          </Button>
        </div>
      </div>
    </header>
  );
}
