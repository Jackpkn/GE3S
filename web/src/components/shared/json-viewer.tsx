"use client";

import { useState } from "react";
import { Check, ChevronDown, ChevronRight, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";

interface JsonViewerProps {
  title: string;
  data: unknown;
  defaultOpen?: boolean;
}

export function JsonViewer({ title, data, defaultOpen = false }: JsonViewerProps) {
  const [open, setOpen] = useState(defaultOpen);
  const [copied, setCopied] = useState(false);

  const formatted = JSON.stringify(data, null, 2);

  async function handleCopy() {
    await navigator.clipboard.writeText(formatted);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="overflow-hidden rounded-xl border border-border/80 bg-muted/30">
      <div className="flex items-center justify-between px-3 py-2">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          className="flex items-center gap-1.5 text-xs font-medium text-foreground/80 transition-colors hover:text-primary"
        >
          {open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
          {title}
        </button>
        <Button
          variant="ghost"
          size="sm"
          onClick={handleCopy}
          className="h-6 gap-1 px-2 text-[11px] text-muted-foreground hover:text-foreground"
        >
          {copied ? <Check className="size-3 text-emerald-700" /> : <Copy className="size-3" />}
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      {open && (
        <pre className="max-h-80 overflow-auto border-t border-border/70 bg-card p-3.5 font-mono text-xs leading-relaxed text-foreground/85">
          {formatted}
        </pre>
      )}
    </div>
  );
}
