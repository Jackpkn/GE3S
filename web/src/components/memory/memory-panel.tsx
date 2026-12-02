"use client";

import { useState } from "react";
import { Brain, Loader2, Plus, Search, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { MemoryCategory, MemoryRecord } from "@/lib/ge3s-types";

interface MemoryPanelProps {
  memories: MemoryRecord[];
  onChanged: () => void;
}

const CATEGORY_STYLE: Record<MemoryCategory, { label: string; className: string }> = {
  semantic: {
    label: "Semantic",
    className: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  preference: {
    label: "Preference",
    className: "border-sky-200 bg-sky-50 text-sky-800",
  },
  episodic: {
    label: "Episodic",
    className: "border-amber-200 bg-amber-50 text-amber-800",
  },
};

export function MemoryPanel({ memories, onChanged }: MemoryPanelProps) {
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [memoryKey, setMemoryKey] = useState("");
  const [category, setCategory] = useState<MemoryCategory>("preference");
  const [content, setContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const visible = memories.filter((m) => {
    if (categoryFilter !== "all" && m.category !== categoryFilter) return false;
    if (!search.trim()) return true;
    const q = search.trim().toLowerCase();
    return (
      m.memory_key.toLowerCase().includes(q) ||
      m.content.toLowerCase().includes(q) ||
      (m.source_agent ?? "").toLowerCase().includes(q)
    );
  });

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!memoryKey.trim() || !content.trim() || saving) return;
    setSaving(true);
    setError(null);
    try {
      const res = await fetch("/api/ge3s/memory", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          memory_key: memoryKey.trim(),
          category,
          content: content.trim(),
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.error?.message || `Failed to save memory (${res.status})`);
      }
      setMemoryKey("");
      setContent("");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save memory.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(memoryId: string) {
    setDeletingId(memoryId);
    setError(null);
    try {
      const res = await fetch(`/api/ge3s/memory/${encodeURIComponent(memoryId)}`, {
        method: "DELETE",
      });
      if (!res.ok) {
        throw new Error(`Failed to delete memory (${res.status})`);
      }
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete memory.");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
      <Card className="h-fit space-y-4 border-border/80 bg-card p-5 xl:col-span-4">
        <div className="flex items-start gap-2.5">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Brain className="size-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-foreground">Add or Update Memory</h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Injected below the static prompt cache breakpoint inside{" "}
              <code className="font-mono">&lt;org_memory&gt;</code> tags across all threads.
            </p>
          </div>
        </div>

        <form onSubmit={handleSave} className="space-y-3">
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-foreground">Canonical Key</label>
            <Input
              value={memoryKey}
              onChange={(e) => setMemoryKey(e.target.value)}
              placeholder="e.g. preference.ef_source or facility.dubai_hq"
              className="font-mono text-xs"
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-foreground">Category</label>
            <Select
              value={category}
              onValueChange={(val) => {
                if (val === "semantic" || val === "preference" || val === "episodic") {
                  setCategory(val);
                }
              }}
            >
              <SelectTrigger className="w-full text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="semantic">Semantic (Org & facility facts)</SelectItem>
                <SelectItem value="preference">Preference (Standards, EF source, units)</SelectItem>
                <SelectItem value="episodic">Episodic (Verified run conclusion)</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-foreground">Fact / Preference</label>
            <Textarea
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="e.g. Prefer IEA 2024 emission factors for UAE electricity and report in GRI + ESRS."
              rows={3}
              className="text-xs"
            />
          </div>

          {error && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-xs text-destructive">
              {error}
            </div>
          )}

          <Button
            type="submit"
            disabled={saving || !memoryKey.trim() || !content.trim()}
            className="w-full gap-1.5 text-xs"
          >
            {saving ? <Loader2 className="size-3.5 animate-spin" /> : <Plus className="size-3.5" />}
            Save to Org Memory
          </Button>
        </form>
      </Card>

      <div className="space-y-4 xl:col-span-8">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {(["all", "semantic", "preference", "episodic"] as const).map((cat) => (
              <Button
                key={cat}
                size="sm"
                variant={categoryFilter === cat ? "default" : "outline"}
                onClick={() => setCategoryFilter(cat)}
                className="h-7 px-2.5 text-xs capitalize"
              >
                {cat}
              </Button>
            ))}
          </div>
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute top-2 left-2.5 size-3.5 text-muted-foreground" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search memories..."
              className="h-8 bg-card pl-8 text-xs"
            />
          </div>
        </div>

        {visible.length === 0 ? (
          <Card className="border-dashed border-border bg-card/50 p-10 text-center">
            <p className="text-sm font-medium text-foreground">No organization memories yet</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Chat with GE³S AI or add a preference on the left. Durable facility facts, preferred
              EF sources, and verified run conclusions are automatically extracted and deduplicated.
            </p>
          </Card>
        ) : (
          <div className="space-y-2.5">
            {visible.map((mem) => {
              const style = CATEGORY_STYLE[mem.category];
              return (
                <Card
                  key={mem.memory_id}
                  className="flex items-start justify-between gap-3 border-border/80 bg-card p-4"
                >
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="outline" className={`text-[10px] ${style.className}`}>
                        {style.label}
                      </Badge>
                      <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] text-foreground">
                        {mem.memory_key}
                      </code>
                      {mem.source_agent && (
                        <Badge variant="secondary" className="font-mono text-[10px]">
                          {mem.source_agent}
                        </Badge>
                      )}
                    </div>
                    <p className="text-sm leading-relaxed text-foreground">{mem.content}</p>
                    <p className="font-mono text-[10px] text-muted-foreground">
                      Updated {new Date(mem.updated_at).toLocaleString()} · confidence{" "}
                      {Math.round(mem.confidence * 100)}%
                    </p>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => handleDelete(mem.memory_id)}
                    disabled={deletingId === mem.memory_id}
                    className="size-8 shrink-0 p-0 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                    title="Delete memory"
                  >
                    {deletingId === mem.memory_id ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : (
                      <Trash2 className="size-3.5" />
                    )}
                  </Button>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
