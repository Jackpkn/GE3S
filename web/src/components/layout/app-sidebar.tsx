"use client";

import { useState } from "react";
import {
  BarChart3,
  Bot,
  BookMarked,
  Leaf,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  SquarePen,
  Trash2,
  Workflow,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ChatThreadSummary, WorkspaceSection } from "@/lib/ge3s-types";

interface AppSidebarProps {
  activeSection: WorkspaceSection;
  onSelectSection: (section: WorkspaceSection) => void;
  threads: ChatThreadSummary[];
  activeThreadId: string | null;
  onSelectThread: (threadId: string) => void;
  onNewChat: () => void;
  onDeleteThread: (threadId: string) => void;
  agentsCount: number;
  memoryCount: number;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const SUITE_SHORT: Record<string, string> = {
  "GHG Accounting": "GHG",
  "Sustainability Data Management": "SDM",
  "Climate Risk": "Climate",
  "ESG Rating": "ESG",
  "Sustainable Materials": "Materials",
};

function formatShortTime(iso: string): string {
  const diffMs = Date.now() - new Date(iso).getTime();
  if (!Number.isFinite(diffMs) || diffMs < 60_000) return "Now";
  const mins = Math.floor(diffMs / 60_000);
  if (mins < 60) return `${mins}m`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h`;
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function AppSidebar({
  activeSection,
  onSelectSection,
  threads,
  activeThreadId,
  onSelectThread,
  onNewChat,
  onDeleteThread,
  agentsCount,
  memoryCount,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: AppSidebarProps) {
  const [filter, setFilter] = useState("");

  const filteredThreads = filter.trim()
    ? threads.filter(
        (t) =>
          t.title.toLowerCase().includes(filter.trim().toLowerCase()) ||
          t.tool_suites.some((s) => s.toLowerCase().includes(filter.trim().toLowerCase())),
      )
    : threads;

  const navItems: Array<{
    id: WorkspaceSection;
    label: string;
    icon: typeof Bot;
    count?: number;
  }> = [
    { id: "workbench", label: "Agents", icon: Bot, count: agentsCount || 10 },
    { id: "pipeline", label: "Data Pipeline", icon: Workflow },
    { id: "memory", label: "Memory", icon: BookMarked, count: memoryCount || undefined },
    { id: "telemetry", label: "Usage & Audit", icon: BarChart3 },
  ];

  const renderContent = (isCompact: boolean) => (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      <div
        className={`flex h-12 shrink-0 items-center px-3 ${
          isCompact ? "justify-center" : "justify-between"
        }`}
      >
        {!isCompact && (
          <button
            type="button"
            onClick={() => {
              onNewChat();
              onCloseMobile();
            }}
            className="flex items-center gap-2 rounded-lg px-1 py-1 text-left transition-opacity hover:opacity-85"
          >
            <div className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Leaf className="size-3.5" />
            </div>
            <span className="font-heading text-[15px] font-bold tracking-tight text-foreground">
              GE<sup className="text-[10px]">3</sup>S
            </span>
          </button>
        )}
        <Button
          variant="ghost"
          size="sm"
          onClick={mobileOpen ? onCloseMobile : onToggleCollapse}
          className="size-8 p-0 text-muted-foreground hover:bg-sidebar-accent hover:text-foreground"
          title={isCompact ? "Expand sidebar (⌘B)" : "Collapse sidebar (⌘B)"}
        >
          {mobileOpen ? (
            <X className="size-4" />
          ) : isCompact ? (
            <PanelLeftOpen className="size-4" />
          ) : (
            <PanelLeftClose className="size-4" />
          )}
        </Button>
      </div>

      <div className="px-2.5 pt-1 pb-2">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          title="New chat"
          className={`flex h-9 w-full items-center gap-2 rounded-xl border border-sidebar-border bg-card text-xs font-medium text-foreground shadow-2xs transition-colors hover:border-primary/30 hover:bg-card/80 ${
            isCompact ? "justify-center px-0" : "px-3"
          }`}
        >
          <SquarePen className="size-3.5 shrink-0 text-primary" />
          {!isCompact && <span>New chat</span>}
        </button>
      </div>

      <nav className="space-y-0.5 px-2 pb-3" aria-label="Workspace tools">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onSelectSection(item.id);
                onCloseMobile();
              }}
              title={isCompact ? item.label : undefined}
              className={`flex w-full items-center rounded-lg px-2.5 py-2 text-[13px] transition-colors ${
                isCompact ? "justify-center" : "justify-between"
              } ${
                active
                  ? "bg-sidebar-accent font-medium text-foreground"
                  : "text-muted-foreground hover:bg-sidebar-accent/70 hover:text-foreground"
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className={`size-4 shrink-0 ${active ? "text-primary" : ""}`} />
                {!isCompact && <span className="truncate">{item.label}</span>}
              </span>
              {!isCompact && typeof item.count === "number" && (
                <span className="text-[11px] text-muted-foreground">{item.count}</span>
              )}
            </button>
          );
        })}
      </nav>

      {!isCompact && (
        <div className="flex min-h-0 flex-1 flex-col border-t border-sidebar-border/80 px-2.5 pt-3 pb-3">
          <div className="mb-2 flex items-center justify-between px-1.5">
            <span className="text-[11px] font-medium text-muted-foreground">Recents</span>
            {threads.length > 0 && (
              <span className="text-[11px] text-muted-foreground/70">{threads.length}</span>
            )}
          </div>

          {threads.length > 4 && (
            <div className="relative mb-2">
              <Search className="pointer-events-none absolute top-2 left-2.5 size-3.5 text-muted-foreground/70" />
              <Input
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                placeholder="Search chats..."
                className="h-7.5 rounded-lg border-sidebar-border bg-card/80 pl-8 text-xs shadow-none"
              />
            </div>
          )}

          <div className="min-h-0 flex-1 space-y-0.5 overflow-y-auto">
            {filteredThreads.length === 0 ? (
              <p className="px-2 py-6 text-center text-xs text-muted-foreground/75">
                {threads.length === 0 ? "Your conversations appear here" : "No matches"}
              </p>
            ) : (
              filteredThreads.map((thread) => {
                const isSelected = activeSection === "chat" && activeThreadId === thread.thread_id;
                return (
                  <div
                    key={thread.thread_id}
                    className={`group relative rounded-lg transition-colors ${
                      isSelected
                        ? "bg-sidebar-accent text-foreground"
                        : "text-foreground/80 hover:bg-sidebar-accent/60"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        onSelectThread(thread.thread_id);
                        onCloseMobile();
                      }}
                      className="w-full px-2.5 py-2 pr-8 text-left"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`truncate text-[13px] ${
                            isSelected ? "font-medium text-foreground" : ""
                          }`}
                        >
                          {thread.title}
                        </span>
                        <span className="shrink-0 text-[10px] text-muted-foreground/75">
                          {formatShortTime(thread.updated_at)}
                        </span>
                      </div>
                      {thread.tool_suites.length > 0 && (
                        <div className="mt-1 flex flex-wrap gap-1">
                          {thread.tool_suites.slice(0, 3).map((suite) => (
                            <span
                              key={suite}
                              className="rounded bg-background/80 px-1.5 py-0.5 text-[10px] text-muted-foreground"
                            >
                              {SUITE_SHORT[suite] ?? suite}
                            </span>
                          ))}
                        </div>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteThread(thread.thread_id);
                      }}
                      className="absolute top-2 right-1.5 rounded-md p-1 text-muted-foreground opacity-0 transition-opacity hover:bg-destructive/10 hover:text-destructive group-hover:opacity-100"
                      title="Delete conversation"
                      aria-label={`Delete ${thread.title}`}
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-sidebar-border transition-[width] duration-200 lg:block ${
          collapsed ? "w-15" : "w-[260px]"
        }`}
      >
        {renderContent(collapsed)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-foreground/20 backdrop-blur-xs"
            onClick={onCloseMobile}
          />
          <aside className="relative z-10 w-[272px] max-w-[82vw] border-r border-sidebar-border shadow-xl">
            {renderContent(false)}
          </aside>
        </div>
      )}
    </>
  );
}
