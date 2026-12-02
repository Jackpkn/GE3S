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
    <div className="rounded-lg border border-border bg-muted/40">
      <div className="flex items-center justify-between px-3 py-2">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          className="flex items-center gap-1.5 text-xs font-medium text-foreground/85 hover:text-primary"
        >
          {open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
          {title}
        </button>
        <Button
          variant="ghost"
          size="sm"
          onClick={handleCopy}
          className="h-6 gap-1 px-2 text-[11px] text-muted-foreground"
        >
          {copied ? <Check className="size-3 text-emerald-700" /> : <Copy className="size-3" />}
          {copied ? "Copied" : "Copy JSON"}
        </Button>
      </div>
      {open && (
        <pre className="max-h-96 overflow-auto border-t border-border bg-card/80 p-3 font-mono text-xs leading-relaxed text-foreground/90">
          {formatted}
        </pre>
      )}
    </div>
  );
}
