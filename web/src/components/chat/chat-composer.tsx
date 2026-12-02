"use client";

import { useEffect, useRef } from "react";
import { BookMarked, Sparkles } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { AgentSpec } from "@/lib/ge3s-types";

interface ChatComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  loading: boolean;
  agents: AgentSpec[];
  preferredAgent: string;
  onPreferredAgentChange: (value: string) => void;
  useMemory: boolean;
  onToggleMemory: () => void;
  placeholder?: string;
  autoFocus?: boolean;
}

function SendPaperPlaneIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className="size-[17px] translate-x-[0.5px]"
    >
      <path
        d="M3.478 2.404a.75.75 0 0 0-.926.941l2.432 7.905H13.5a.75.75 0 0 1 0 1.5H4.984l-2.432 7.905a.75.75 0 0 0 .926.94 60.519 60.519 0 0 0 18.445-8.986.75.75 0 0 0 0-1.218A60.517 60.517 0 0 0 3.478 2.404Z"
        fill="currentColor"
      />
    </svg>
  );
}

function StopSquareIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" className="size-3.5">
      <rect x="5" y="5" width="14" height="14" rx="2.5" fill="currentColor" />
    </svg>
  );
}

function formatAgentLabel(name: string): string {
  const parts = name.split(".");
  const label = (parts[1] ?? name).replaceAll("_", " ");
  return label.replace(/\b\w/g, (c) => c.toUpperCase());
}

export function ChatComposer({
  value,
  onChange,
  onSubmit,
  onStop,
  loading,
  agents,
  preferredAgent,
  onPreferredAgentChange,
  useMemory,
  onToggleMemory,
  placeholder = "Ask anything about emissions, ESG, climate risk, or suppliers...",
  autoFocus = false,
}: ChatComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [value]);

  useEffect(() => {
    if (autoFocus) {
      textareaRef.current?.focus();
    }
  }, [autoFocus]);

  const canSend = value.trim().length > 0 && !loading;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (canSend) onSubmit();
      }}
      className="mx-auto w-full max-w-3xl"
    >
      <div className="rounded-[24px] border border-border/90 bg-card px-4 pt-3.5 pb-2.5 shadow-[0_8px_28px_-8px_rgba(12,38,30,0.08)] transition-all focus-within:border-primary/40 focus-within:shadow-[0_12px_36px_-8px_rgba(12,38,30,0.12)] focus-within:ring-4 focus-within:ring-primary/[0.06]">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              if (canSend) onSubmit();
            }
          }}
          placeholder={placeholder}
          rows={1}
          className="max-h-[200px] min-h-[44px] w-full resize-none bg-transparent text-[15px] leading-relaxed text-foreground placeholder:text-muted-foreground/70 focus:outline-none"
        />

        <div className="mt-2 flex items-center justify-between gap-2 pt-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <Select
              value={preferredAgent}
              onValueChange={(val) => {
                if (val) onPreferredAgentChange(val);
              }}
            >
              <SelectTrigger className="h-7.5 w-auto max-w-[200px] gap-1.5 rounded-full border-transparent bg-muted/60 px-2.5 text-xs font-medium text-muted-foreground shadow-none hover:bg-muted hover:text-foreground">
                <Sparkles className="size-3 shrink-0 text-primary" />
                <SelectValue placeholder="All agents" />
              </SelectTrigger>
              <SelectContent align="start">
                <SelectItem value="auto">All agents</SelectItem>
                {agents.map((agent) => (
                  <SelectItem key={agent.name} value={agent.name}>
                    <span className="text-xs">{formatAgentLabel(agent.name)}</span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <button
              type="button"
              onClick={onToggleMemory}
              className={`inline-flex h-7.5 items-center gap-1.5 rounded-full px-2.5 text-xs font-medium transition-colors ${
                useMemory
                  ? "bg-primary/10 text-primary hover:bg-primary/15"
                  : "bg-muted/60 text-muted-foreground hover:bg-muted hover:text-foreground"
              }`}
              title={
                useMemory
                  ? "Organization memory enabled"
                  : "Organization memory disabled for this message"
              }
            >
              <BookMarked className="size-3" />
              <span>Memory</span>
            </button>
          </div>

          {loading ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Stop generating"
              title="Stop generating"
              className="flex size-9 shrink-0 items-center justify-center rounded-full bg-foreground text-background transition-transform hover:scale-105 active:scale-95"
            >
              <StopSquareIcon />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!canSend}
              aria-label="Send message"
              title="Send message"
              className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-xs transition-all hover:bg-primary/90 hover:scale-[1.03] active:scale-95 disabled:cursor-not-allowed disabled:bg-muted disabled:text-muted-foreground/45 disabled:shadow-none disabled:hover:scale-100"
            >
              <SendPaperPlaneIcon />
            </button>
          )}
        </div>
      </div>
    </form>
  );
}
