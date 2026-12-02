"use client";

import { Children, Fragment, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

interface MarkdownProseProps {
  content: string;
}

/**
 * Normalize LaTeX \[...\] and \(...\) delimiters to $$...$$ / $...$ outside fenced code blocks
 * so remark-math + rehype-katex render equations consistently regardless of model delimiter choice.
 */
function normalizeMathDelimiters(markdown: string): string {
  const segments = markdown.split(/(```[\s\S]*?```)/g);
  return segments
    .map((segment, index) => {
      if (index % 2 === 1) return segment;
      return segment
        .replace(/\\\[([\s\S]*?)\\\]/g, (_match, expr: string) => `\n$$\n${expr.trim()}\n$$\n`)
        .replace(/\\\((.+?)\\\)/g, (_match, expr: string) => `$${expr.trim()}$`);
    })
    .join("");
}

/**
 * Safely convert literal `<br>` tags inside table cells into React `<br />` elements
 * without enabling unsafe raw HTML parsing.
 */
function renderCellBreaks(children: ReactNode): ReactNode {
  return Children.map(children, (child, idx) => {
    if (typeof child !== "string") return child;
    if (!/<br\s*\/?>/i.test(child)) return child;
    const parts = child.split(/<br\s*\/?>/gi);
    return (
      <Fragment key={idx}>
        {parts.map((part, i) => (
          <Fragment key={i}>
            {i > 0 && <br />}
            {part}
          </Fragment>
        ))}
      </Fragment>
    );
  });
}

const MARKDOWN_COMPONENTS: Components = {
  table: ({ children }) => (
    <div className="my-4 w-full overflow-x-auto rounded-xl border border-border/80 bg-card shadow-2xs">
      <table className="w-full min-w-[520px] border-collapse text-left text-[13px]">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-muted/55">{children}</thead>,
  tbody: ({ children }) => <tbody className="divide-y divide-border/60">{children}</tbody>,
  tr: ({ children }) => <tr className="transition-colors hover:bg-muted/25">{children}</tr>,
  th: ({ children }) => (
    <th className="border-b border-border/80 px-3.5 py-2.5 align-top text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
      {renderCellBreaks(children)}
    </th>
  ),
  td: ({ children }) => (
    <td className="px-3.5 py-2.5 align-top text-[13px] leading-relaxed text-foreground/90">
      {renderCellBreaks(children)}
    </td>
  ),
  h1: ({ children }) => (
    <h1 className="mt-5 mb-2 font-heading text-lg font-semibold tracking-tight text-foreground">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="mt-5 mb-2 font-heading text-base font-semibold tracking-tight text-foreground">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="mt-4 mb-1.5 font-heading text-[15px] font-semibold text-foreground">
      {children}
    </h3>
  ),
  hr: () => <hr className="my-5 border-border/70" />,
  blockquote: ({ children }) => (
    <blockquote className="my-3 border-l-2 border-primary/40 pl-3.5 text-sm text-muted-foreground">
      {children}
    </blockquote>
  ),
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="font-medium text-primary underline decoration-primary/35 underline-offset-2 hover:decoration-primary"
    >
      {children}
    </a>
  ),
};

export function MarkdownProse({ content }: MarkdownProseProps) {
  const normalized = normalizeMathDelimiters(content);
  return (
    <div className="space-y-3 text-[15px] leading-[1.7] text-foreground [&_code]:rounded-md [&_code]:bg-muted [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-[13px] [&_ol]:ml-5 [&_ol]:list-decimal [&_ol]:space-y-1.5 [&_pre]:my-3 [&_pre]:overflow-x-auto [&_pre]:rounded-xl [&_pre]:bg-muted/70 [&_pre]:p-3.5 [&_pre_code]:bg-transparent [&_pre_code]:p-0 [&_strong]:font-semibold [&_ul]:ml-5 [&_ul]:list-disc [&_ul]:space-y-1.5">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { strict: false, throwOnError: false }]]}
        components={MARKDOWN_COMPONENTS}
      >
        {normalized}
      </ReactMarkdown>
    </div>
  );
}
