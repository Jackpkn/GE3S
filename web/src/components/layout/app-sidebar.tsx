"use client";

import { useState } from "react";
import {
  BookMarked,
  Leaf,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  SlidersHorizontal,
  SquarePen,
  Sun,
  Trash2,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { ChatThreadSummary, WorkspaceSection } from "@/lib/ge3s-types";

interface AppSidebarProps {
  activeSection: WorkspaceSection;
  onSelectSection: (section: WorkspaceSection) => void;
  threads: ChatThreadSummary[];
  activeThreadId: string | null;
  onSelectThread: (threadId: string) => void;
  onNewChat: () => void;
  onDeleteThread: (threadId: string) => void;
  memoryCount: number;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  theme: "dark" | "light";
  onToggleTheme: () => void;
}

export function AppSidebar({
  activeSection,
  onSelectSection,
  threads,
  activeThreadId,
  onSelectThread,
  onNewChat,
  onDeleteThread,
  memoryCount,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  theme,
  onToggleTheme,
}: AppSidebarProps) {
  const [searchOpen, setSearchOpen] = useState(false);
  const [filter, setFilter] = useState("");

  const filteredThreads = filter.trim()
    ? threads.filter((t) => t.title.toLowerCase().includes(filter.trim().toLowerCase()))
    : threads;

  const isDevSection =
    activeSection === "workbench" ||
    activeSection === "pipeline" ||
    activeSection === "telemetry";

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
            className="flex items-center gap-2 rounded-lg px-1 py-1 text-left transition-opacity hover:opacity-80"
          >
            <Leaf className="size-4 text-primary" />
            <span className="font-heading text-[15px] font-semibold tracking-tight text-foreground">
              GE<sup className="text-[10px]">3</sup>S
            </span>
          </button>
        )}

        <div className="flex items-center gap-0.5">
          {!isCompact && !mobileOpen && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setSearchOpen((prev) => !prev);
                if (searchOpen) setFilter("");
              }}
              className="size-8 p-0 text-muted-foreground hover:bg-sidebar-accent hover:text-foreground"
              title="Search conversations"
              aria-label="Search conversations"
            >
              <Search className="size-4" />
            </Button>
          )}
          <Button
            variant="ghost"
            size="sm"
            onClick={mobileOpen ? onCloseMobile : onToggleCollapse}
            className="size-8 p-0 text-muted-foreground hover:bg-sidebar-accent hover:text-foreground"
            title={isCompact ? "Expand sidebar (⌘B)" : "Collapse sidebar (⌘B)"}
            aria-label={isCompact ? "Expand sidebar" : "Collapse sidebar"}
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
      </div>

      <div className="space-y-0.5 px-2 pt-1 pb-2">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          title="New chat"
          className={`flex h-9 w-full items-center gap-2.5 rounded-lg px-2.5 text-[13px] font-medium text-foreground/90 transition-colors hover:bg-sidebar-accent ${
            isCompact ? "justify-center px-0" : ""
          }`}
        >
          <SquarePen className="size-4 shrink-0 text-muted-foreground" />
          {!isCompact && <span>New chat</span>}
        </button>

        <button
          type="button"
          onClick={() => {
            onSelectSection("memory");
            onCloseMobile();
          }}
          title="Memory"
          className={`flex h-9 w-full items-center rounded-lg px-2.5 text-[13px] transition-colors ${
            isCompact ? "justify-center px-0" : "justify-between"
          } ${
            activeSection === "memory"
              ? "bg-sidebar-accent font-medium text-foreground"
              : "text-foreground/80 hover:bg-sidebar-accent"
          }`}
        >
          <span className="flex items-center gap-2.5">
            <BookMarked className="size-4 shrink-0 text-muted-foreground" />
            {!isCompact && <span>Memory</span>}
          </span>
          {!isCompact && memoryCount > 0 && (
            <span className="text-[11px] text-muted-foreground">{memoryCount}</span>
          )}
        </button>
      </div>

      {!isCompact && searchOpen && (
        <div className="px-2.5 pb-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-2 left-2.5 size-3.5 text-muted-foreground" />
            <input
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Search recents..."
              autoFocus
              className="h-8 w-full rounded-lg border border-sidebar-border bg-card/70 pr-7 pl-8 text-xs text-foreground placeholder:text-muted-foreground focus:border-primary/40 focus:outline-none"
            />
            {filter && (
              <button
                type="button"
                onClick={() => setFilter("")}
                className="absolute top-2 right-2 text-muted-foreground hover:text-foreground"
              >
                <X className="size-3.5" />
              </button>
            )}
          </div>
        </div>
      )}

      {!isCompact ? (
        <div className="flex min-h-0 flex-1 flex-col px-2 pt-3 pb-2">
          <div className="mb-1.5 px-2.5 text-[11px] font-medium text-muted-foreground/75">
            Recents
          </div>

          <div className="min-h-0 flex-1 space-y-0.5 overflow-y-auto">
            {filteredThreads.length === 0 ? (
              <p className="px-2.5 py-4 text-xs text-muted-foreground/60">
                {threads.length === 0 ? "No conversations yet" : "No matches"}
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
                        : "text-sidebar-foreground/85 hover:bg-sidebar-accent/70 hover:text-foreground"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        onSelectThread(thread.thread_id);
                        onCloseMobile();
                      }}
                      className="flex h-9 w-full items-center px-2.5 pr-8 text-left"
                    >
                      <span
                        className={`truncate text-[13px] ${isSelected ? "font-medium" : ""}`}
                      >
                        {thread.title}
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteThread(thread.thread_id);
                      }}
                      className="absolute top-1.5 right-1.5 rounded-md p-1 text-muted-foreground opacity-0 transition-opacity hover:bg-destructive/15 hover:text-destructive group-hover:opacity-100"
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
      ) : (
        <div className="flex-1" />
      )}

      <div className="shrink-0 border-t border-sidebar-border p-2">
        <div className={`flex items-center gap-1 ${isCompact ? "flex-col" : "justify-between"}`}>
          <button
            type="button"
            onClick={() => {
              onSelectSection("workbench");
              onCloseMobile();
            }}
            title="Developer Console (Agents, Pipeline & Audit)"
            className={`flex h-8.5 items-center gap-2 rounded-lg px-2.5 text-xs transition-colors ${
              isCompact ? "w-full justify-center px-0" : "flex-1"
            } ${
              isDevSection
                ? "bg-sidebar-accent font-medium text-foreground"
                : "text-muted-foreground hover:bg-sidebar-accent hover:text-foreground"
            }`}
          >
            <SlidersHorizontal className="size-3.5 shrink-0" />
            {!isCompact && <span className="truncate">Developer Console</span>}
          </button>

          <button
            type="button"
            onClick={onToggleTheme}
            title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="flex size-8.5 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-foreground"
          >
            {theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-sidebar-border transition-[width] duration-200 lg:block ${
          collapsed ? "w-14" : "w-[252px]"
        }`}
      >
        {renderContent(collapsed)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-xs"
            onClick={onCloseMobile}
          />
          <aside className="relative z-10 w-[264px] max-w-[82vw] border-r border-sidebar-border shadow-2xl">
            {renderContent(false)}
          </aside>
        </div>
      )}
    </>
  );
}
