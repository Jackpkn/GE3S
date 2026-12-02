"use client";

import { useState } from "react";
import {
  BarChart3,
  Bot,
  Brain,
  Leaf,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Search,
  Trash2,
  Workflow,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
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

const SUITE_BADGE: Record<string, { label: string; className: string }> = {
  "GHG Accounting": {
    label: "GHG",
    className: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  "Sustainability Data Management": {
    label: "SDM",
    className: "border-sky-200 bg-sky-50 text-sky-800",
  },
  "Climate Risk": {
    label: "Climate",
    className: "border-amber-200 bg-amber-50 text-amber-800",
  },
  "ESG Rating": {
    label: "ESG",
    className: "border-teal-200 bg-teal-50 text-teal-800",
  },
  "Sustainable Materials": {
    label: "Materials",
    className: "border-lime-200 bg-lime-50 text-lime-800",
  },
};

function formatShortTime(iso: string): string {
  const diffMs = Date.now() - new Date(iso).getTime();
  if (!Number.isFinite(diffMs) || diffMs < 60_000) return "now";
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
    icon: typeof MessageSquare;
    badge?: string;
  }> = [
    { id: "chat", label: "GE³S AI Chat", icon: MessageSquare },
    { id: "workbench", label: "Agents", icon: Bot, badge: String(agentsCount || 10) },
    { id: "pipeline", label: "SDM → GHG Pipeline", icon: Workflow },
    { id: "telemetry", label: "Credits & Audit", icon: BarChart3 },
    {
      id: "memory",
      label: "Org Memory",
      icon: Brain,
      badge: memoryCount > 0 ? String(memoryCount) : undefined,
    },
  ];

  const sidebarContent = (isCompact: boolean) => (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      <div
        className={`flex items-center border-b border-sidebar-border px-3 py-3 ${
          isCompact ? "justify-center" : "justify-between"
        }`}
      >
        {!isCompact && (
          <div className="flex items-center gap-2.5">
            <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-xs">
              <Leaf className="size-4" />
            </div>
            <div className="leading-tight">
              <div className="text-sm font-bold tracking-tight text-foreground">
                GE<sup className="text-[10px]">3</sup>S AI
              </div>
              <div className="text-[10px] text-muted-foreground">Multi-Agent Suite</div>
            </div>
          </div>
        )}
        <Button
          variant="ghost"
          size="sm"
          onClick={mobileOpen ? onCloseMobile : onToggleCollapse}
          className="size-8 p-0 text-muted-foreground hover:text-foreground"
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

      <div className="p-2.5">
        <Button
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          className={`w-full gap-1.5 shadow-xs ${isCompact ? "px-0" : "justify-start px-3"}`}
          size="sm"
          title="Start a new chat thread"
        >
          <Plus className="size-4 shrink-0" />
          {!isCompact && <span className="text-xs font-semibold">New Chat</span>}
        </Button>
      </div>

      <nav className="space-y-0.5 px-2 pb-2" aria-label="Workspace navigation">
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
              className={`flex w-full items-center rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                isCompact ? "justify-center" : "justify-between"
              } ${
                active
                  ? "bg-primary/12 text-primary"
                  : "text-muted-foreground hover:bg-sidebar-accent hover:text-foreground"
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className="size-4 shrink-0" />
                {!isCompact && <span className="truncate">{item.label}</span>}
              </span>
              {!isCompact && item.badge && (
                <Badge
                  variant={active ? "default" : "secondary"}
                  className="h-5 px-1.5 font-mono text-[10px]"
                >
                  {item.badge}
                </Badge>
              )}
            </button>
          );
        })}
      </nav>

      {!isCompact && (
        <>
          <Separator className="bg-sidebar-border" />
          <div className="flex min-h-0 flex-1 flex-col px-2.5 pt-3 pb-2">
            <div className="mb-2 flex items-center justify-between px-1">
              <span className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                Threads
              </span>
              <span className="font-mono text-[10px] text-muted-foreground">{threads.length}</span>
            </div>

            {threads.length > 3 && (
              <div className="relative mb-2">
                <Search className="pointer-events-none absolute top-2 left-2.5 size-3.5 text-muted-foreground" />
                <Input
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                  placeholder="Filter threads..."
                  className="h-7 bg-card pl-8 text-xs"
                />
              </div>
            )}

            <div className="min-h-0 flex-1 space-y-1 overflow-y-auto pr-0.5">
              {filteredThreads.length === 0 ? (
                <p className="px-2 py-4 text-center text-[11px] text-muted-foreground">
                  {threads.length === 0
                    ? "Start a chat to save multi-agent threads here."
                    : "No matching threads."}
                </p>
              ) : (
                filteredThreads.map((thread) => {
                  const isSelected = activeSection === "chat" && activeThreadId === thread.thread_id;
                  return (
                    <div
                      key={thread.thread_id}
                      className={`group relative rounded-lg border transition-colors ${
                        isSelected
                          ? "border-primary/30 bg-card shadow-2xs"
                          : "border-transparent hover:border-border/60 hover:bg-sidebar-accent/70"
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
                            className={`truncate text-xs ${
                              isSelected
                                ? "font-semibold text-foreground"
                                : "font-medium text-foreground/85"
                            }`}
                          >
                            {thread.title}
                          </span>
                          <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
                            {formatShortTime(thread.updated_at)}
                          </span>
                        </div>
                        {thread.tool_suites.length > 0 && (
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {thread.tool_suites.slice(0, 3).map((suite) => {
                              const meta = SUITE_BADGE[suite] ?? {
                                label: suite,
                                className: "border-border bg-muted text-muted-foreground",
                              };
                              return (
                                <span
                                  key={suite}
                                  className={`rounded border px-1.5 py-0.2 font-mono text-[9px] font-medium ${meta.className}`}
                                >
                                  {meta.label}
                                </span>
                              );
                            })}
                          </div>
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteThread(thread.thread_id);
                        }}
                        className="absolute top-2 right-1.5 rounded p-1 text-muted-foreground opacity-0 transition-opacity hover:bg-destructive/10 hover:text-destructive group-hover:opacity-100"
                        title="Delete thread"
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
        </>
      )}
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-sidebar-border transition-[width] duration-200 lg:block ${
          collapsed ? "w-16" : "w-[272px]"
        }`}
      >
        {sidebarContent(collapsed)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-foreground/25 backdrop-blur-xs"
            onClick={onCloseMobile}
          />
          <aside className="relative z-10 w-[280px] max-w-[82vw] border-r border-sidebar-border shadow-xl">
            {sidebarContent(false)}
          </aside>
        </div>
      )}
    </>
  );
}
