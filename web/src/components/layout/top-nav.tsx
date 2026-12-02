"use client";

import { Leaf, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { HealthStatus } from "@/lib/ge3s-types";

interface TopNavProps {
  health: HealthStatus | null;
  offline: boolean;
  onRefresh: () => void;
  refreshing: boolean;
}

export function TopNav({ health, offline, onRefresh, refreshing }: TopNavProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-border/80 bg-card/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex size-9 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-xs">
            <Leaf className="size-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-bold tracking-tight text-foreground">
                GE<sup className="text-[10px]">3</sup>S AI
              </h1>
              <Badge variant="secondary" className="font-mono text-[10px]">
                Platform Suite
              </Badge>
            </div>
            <p className="text-[11px] text-muted-foreground">
              Putting Sustainability Into Practice · Multi-Agent Console
            </p>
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
              <Badge variant="outline" className="hidden font-mono text-[11px] text-muted-foreground md:inline-flex">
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
