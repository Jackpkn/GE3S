"use client";

import { Menu, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { WorkspaceSection } from "@/lib/ge3s-types";

interface TopNavProps {
  activeSection: WorkspaceSection;
  activeThreadTitle?: string | null;
  offline: boolean;
  onRefresh: () => void;
  refreshing: boolean;
  onOpenMobileSidebar: () => void;
}

const SECTION_LABEL: Record<WorkspaceSection, string> = {
  chat: "",
  workbench: "Developer Console",
  pipeline: "Developer Console",
  telemetry: "Developer Console",
  memory: "Memory",
};

export function TopNav({
  activeSection,
  activeThreadTitle,
  offline,
  onRefresh,
  refreshing,
  onOpenMobileSidebar,
}: TopNavProps) {
  const title = activeSection === "chat" ? activeThreadTitle || "" : SECTION_LABEL[activeSection];

  return (
    <header
      className={`sticky top-0 z-20 flex h-12 shrink-0 items-center justify-between gap-3 bg-background/80 px-4 backdrop-blur-md sm:px-6 ${
        activeSection === "chat" ? "" : "border-b border-border/60"
      }`}
    >
      <div className="flex min-w-0 items-center gap-2.5">
        <Button
          variant="ghost"
          size="sm"
          onClick={onOpenMobileSidebar}
          className="size-8 shrink-0 p-0 text-muted-foreground lg:hidden"
          aria-label="Open navigation sidebar"
        >
          <Menu className="size-4" />
        </Button>
        {title && <h1 className="truncate text-sm font-medium text-foreground/85">{title}</h1>}
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {offline && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-600 dark:text-amber-300">
            <span className="size-1.5 rounded-full bg-amber-500" />
            Offline
          </span>
        )}

        {activeSection !== "chat" && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onRefresh}
            disabled={refreshing}
            className="size-7 p-0 text-muted-foreground hover:text-foreground"
            title="Refresh"
          >
            <RefreshCw className={`size-3.5 ${refreshing ? "animate-spin" : ""}`} />
          </Button>
        )}
      </div>
    </header>
  );
}
