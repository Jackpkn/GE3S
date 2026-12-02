"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ChatView } from "@/components/chat/chat-view";
import { AppSidebar } from "@/components/layout/app-sidebar";
import { DeveloperConsole } from "@/components/layout/developer-console";
import { TopNav } from "@/components/layout/top-nav";
import { MemoryPanel } from "@/components/memory/memory-panel";
import type {
  AgentSpec,
  ChatThreadDetail,
  ChatThreadSummary,
  ChatTurn,
  CreditEstimatesResponse,
  MemoryRecord,
  RunAuditRecord,
  ThreadMessageRecord,
  ThreadSummaryRecord,
  WorkspaceSection,
} from "@/lib/ge3s-types";

function mapPersistedMessages(records: ThreadMessageRecord[]): ChatTurn[] {
  return records.map((m) => ({
    id: m.message_id,
    role: m.role,
    content: m.content,
    mode: m.mode ?? undefined,
    routing_reasoning: m.routing_reasoning ?? undefined,
    invoked_agent: m.invoked_agent,
    tool_suite: m.tool_suite,
    agent_run: m.agent_run,
    agent_runs: m.agent_runs && m.agent_runs.length > 0 ? m.agent_runs : undefined,
    schema_repairs: m.schema_repairs,
    total_tokens: m.total_tokens ?? undefined,
    cache_read_tokens: m.cache_read_tokens ?? undefined,
    total_ai_credits: m.total_ai_credits ?? undefined,
    total_latency_ms: m.total_latency_ms ?? undefined,
    warnings: m.warnings,
  }));
}

export function WorkspaceShell() {
  const [agents, setAgents] = useState<AgentSpec[]>([]);
  const [credits, setCredits] = useState<CreditEstimatesResponse | null>(null);
  const [runs, setRuns] = useState<RunAuditRecord[]>([]);
  const [threads, setThreads] = useState<ChatThreadSummary[]>([]);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [offline, setOffline] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [activeSection, setActiveSection] = useState<WorkspaceSection>("chat");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [chatSessionKey, setChatSessionKey] = useState<string>("new-0");
  const [loadedTurns, setLoadedTurns] = useState<ChatTurn[]>([]);
  const [loadedSummary, setLoadedSummary] = useState<ThreadSummaryRecord | null>(null);
  const [loadingThread, setLoadingThread] = useState(false);
  const threadLoadSeqRef = useRef(0);
  const memoryRefreshTimerRef = useRef<number | null>(null);

  const applyTheme = useCallback((next: "dark" | "light") => {
    setTheme(next);
    document.documentElement.classList.toggle("dark", next === "dark");
    try {
      window.localStorage.setItem("ge3s-theme", next);
    } catch {
      // Ignore storage access errors in private browsing
    }
  }, []);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("ge3s-theme");
      if (saved === "light" || saved === "dark") {
        document.documentElement.classList.toggle("dark", saved === "dark");
        if (saved === "light") {
          Promise.resolve().then(() => setTheme("light"));
        }
      }
    } catch {
      // Ignore storage access errors
    }
  }, []);

  const fetchLiveSnapshot = useCallback(async () => {
    const [hRes, aRes, cRes, rRes, tRes, mRes] = await Promise.all([
      fetch("/api/ge3s/health"),
      fetch("/api/ge3s/agents"),
      fetch("/api/ge3s/credits"),
      fetch("/api/ge3s/runs?limit=25"),
      fetch("/api/ge3s/threads?limit=50"),
      fetch("/api/ge3s/memory?limit=100"),
    ]);

    if (!hRes.ok) {
      return { ok: false as const };
    }

    const nextAgents = aRes.ok
      ? (((await aRes.json()) as { agents: AgentSpec[] }).agents ?? [])
      : null;
    const nextCredits = cRes.ok ? ((await cRes.json()) as CreditEstimatesResponse) : null;
    const nextRuns = rRes.ok
      ? (((await rRes.json()) as { runs: RunAuditRecord[] }).runs ?? [])
      : null;
    const nextThreads = tRes.ok
      ? (((await tRes.json()) as { threads: ChatThreadSummary[] }).threads ?? [])
      : null;
    const nextMemories = mRes.ok
      ? (((await mRes.json()) as { memories: MemoryRecord[] }).memories ?? [])
      : null;

    return {
      ok: true as const,
      agents: nextAgents,
      credits: nextCredits,
      runs: nextRuns,
      threads: nextThreads,
      memories: nextMemories,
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
      if (snap.agents) setAgents(snap.agents);
      if (snap.credits) setCredits(snap.credits);
      if (snap.runs) setRuns(snap.runs);
      if (snap.threads) setThreads(snap.threads);
      if (snap.memories) setMemories(snap.memories);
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
        if (snap.agents) setAgents(snap.agents);
        if (snap.credits) setCredits(snap.credits);
        if (snap.runs) setRuns(snap.runs);
        if (snap.threads) setThreads(snap.threads);
        if (snap.memories) setMemories(snap.memories);
      })
      .catch(() => {
        if (!cancelled) setOffline(true);
      });
    return () => {
      cancelled = true;
    };
  }, [fetchLiveSnapshot]);

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        setSidebarCollapsed((prev) => !prev);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  useEffect(() => {
    return () => {
      if (memoryRefreshTimerRef.current !== null) {
        window.clearTimeout(memoryRefreshTimerRef.current);
      }
    };
  }, []);

  async function handleSelectThread(threadId: string) {
    const seq = ++threadLoadSeqRef.current;
    setActiveSection("chat");
    setActiveThreadId(threadId);
    setLoadingThread(true);
    try {
      const res = await fetch(`/api/ge3s/threads/${encodeURIComponent(threadId)}`);
      if (seq !== threadLoadSeqRef.current) return;
      if (res.ok) {
        const detail = (await res.json()) as ChatThreadDetail;
        setLoadedTurns(mapPersistedMessages(detail.messages));
        setLoadedSummary(detail.summary ?? null);
        setChatSessionKey(`thread-${threadId}-${seq}`);
      }
    } finally {
      if (seq === threadLoadSeqRef.current) {
        setLoadingThread(false);
      }
    }
  }

  function handleNewChat() {
    threadLoadSeqRef.current += 1;
    setActiveSection("chat");
    setActiveThreadId(null);
    setLoadedTurns([]);
    setLoadedSummary(null);
    setLoadingThread(false);
    setChatSessionKey(`new-${Date.now()}`);
  }

  async function handleDeleteThread(threadId: string) {
    setThreads((prev) => prev.filter((t) => t.thread_id !== threadId));
    if (activeThreadId === threadId) {
      handleNewChat();
    }
    await fetch(`/api/ge3s/threads/${encodeURIComponent(threadId)}`, { method: "DELETE" });
    loadLiveState();
  }

  function handleChatRunComplete() {
    loadLiveState();
    if (memoryRefreshTimerRef.current !== null) {
      window.clearTimeout(memoryRefreshTimerRef.current);
    }
    memoryRefreshTimerRef.current = window.setTimeout(() => {
      loadLiveState();
      memoryRefreshTimerRef.current = null;
    }, 2200);
  }

  const activeThreadTitle = activeThreadId
    ? (threads.find((t) => t.thread_id === activeThreadId)?.title ?? null)
    : null;

  const isDevSection =
    activeSection === "workbench" ||
    activeSection === "pipeline" ||
    activeSection === "telemetry";

  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      <AppSidebar
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        threads={threads}
        activeThreadId={activeThreadId}
        onSelectThread={handleSelectThread}
        onNewChat={handleNewChat}
        onDeleteThread={handleDeleteThread}
        memoryCount={memories.length}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
        theme={theme}
        onToggleTheme={() => applyTheme(theme === "dark" ? "light" : "dark")}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <TopNav
          activeSection={activeSection}
          activeThreadTitle={activeThreadTitle}
          offline={offline}
          onRefresh={loadLiveState}
          refreshing={refreshing}
          onOpenMobileSidebar={() => setMobileSidebarOpen(true)}
        />

        {offline && (
          <div className="border-b border-amber-500/30 bg-amber-500/10 px-4 py-2 text-center text-xs text-amber-700 dark:text-amber-300">
            Backend service is offline. Start it with{" "}
            <code className="rounded bg-amber-500/15 px-1.5 py-0.5 font-mono">
              uv run ge3s-agents
            </code>{" "}
            to enable live responses.
          </div>
        )}

        {activeSection === "chat" ? (
          <main className="flex min-h-0 flex-1 flex-col overflow-hidden">
            <ChatView
              key={chatSessionKey}
              agents={agents}
              threadId={activeThreadId}
              initialTurns={loadedTurns}
              threadSummary={loadedSummary}
              loadingThread={loadingThread}
              onThreadResolved={(resolvedId) => {
                setActiveThreadId(resolvedId);
                loadLiveState();
              }}
              onRunComplete={handleChatRunComplete}
            />
          </main>
        ) : (
          <main className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-8">
            <div className="mx-auto w-full max-w-6xl">
              {activeSection === "memory" && (
                <MemoryPanel memories={memories} onChanged={loadLiveState} />
              )}

              {isDevSection && (
                <DeveloperConsole
                  agents={agents}
                  credits={credits}
                  runs={runs}
                  onRefresh={loadLiveState}
                  refreshing={refreshing}
                />
              )}
            </div>
          </main>
        )}
      </div>
    </div>
  );
}
