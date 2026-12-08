"use client";

import React, { type ReactNode } from "react";
import { ExternalLink } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

function renderInline(text: string): ReactNode[] {
  const tokens: ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|https?:\/\/[^\s<)]+)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      tokens.push(text.slice(lastIndex, match.index));
    }
    const raw = match[0];
    if (raw.startsWith("**") && raw.endsWith("**")) {
      tokens.push(
        <strong key={`${match.index}-b`} className="font-bold text-[#0B0F19]">
          {raw.slice(2, -2)}
        </strong>
      );
    } else if (raw.startsWith("`") && raw.endsWith("`")) {
      tokens.push(
        <code
          key={`${match.index}-c`}
          className="rounded border border-slate-900/10 bg-slate-900/[0.045] px-1.5 py-0.5 font-mono text-[11.5px] font-medium text-[#0B0F19]"
        >
          {raw.slice(1, -1)}
        </code>
      );
    } else if (raw.startsWith("http")) {
      tokens.push(
        <a
          key={`${match.index}-u`}
          href={raw}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-0.5 font-mono text-[11.5px] text-[#2563EB] underline underline-offset-2 hover:text-[#1D4ED8]"
        >
          {raw}
          <ExternalLink className="h-2.5 w-2.5" />
        </a>
      );
    }
    lastIndex = pattern.lastIndex;
  }
  if (lastIndex < text.length) {
    tokens.push(text.slice(lastIndex));
  }
  return tokens;
}

function renderKvValue(key: string, rawVal: string): ReactNode {
  const k = key.toLowerCase();
  if (k === "status") {
    const norm = rawVal.toLowerCase();
    return (
      <Badge
        variant={
          norm === "succeeded"
            ? "emerald"
            : norm === "failed"
              ? "destructive"
              : "amber"
        }
      >
        {rawVal}
      </Badge>
    );
  }
  if ((k.includes("amount") || k.includes("price")) && !Number.isNaN(Number(rawVal))) {
    return (
      <strong className="font-mono font-bold text-[#0B0F19] tabular-nums">
        ${Number(rawVal).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
      </strong>
    );
  }
  if (k.endsWith("_id") || k.includes("code") || k.includes("hash")) {
    return (
      <code className="rounded border border-slate-900/10 bg-white px-1.5 py-0.5 font-mono text-[11.5px] font-semibold text-[#1D4ED8]">
        {rawVal}
      </code>
    );
  }
  return renderInline(rawVal);
}

export function SafeMarkdown({
  content,
  className,
}: {
  content: string;
  className?: string;
}) {
  const lines = String(content || "").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let keyCounter = 0;

  while (i < lines.length) {
    const trimmed = lines[i].trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Markdown table
    if (
      trimmed.startsWith("|") &&
      i + 1 < lines.length &&
      lines[i + 1].trim().startsWith("|") &&
      lines[i + 1].includes("---")
    ) {
      const headers = trimmed
        .slice(1, -1)
        .split("|")
        .map((c) => c.trim());
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(
          lines[i]
            .trim()
            .slice(1, -1)
            .split("|")
            .map((c) => c.trim())
        );
        i++;
      }
      blocks.push(
        <div key={keyCounter++} className="my-2.5 overflow-x-auto rounded-lg border border-slate-900/10">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-900/10 bg-[#F9FAFB]">
                {headers.map((h, idx) => (
                  <th key={idx} className="px-3 py-2 font-semibold text-[#0B0F19]">
                    {renderInline(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, rIdx) => (
                <tr key={rIdx} className="border-b border-slate-900/6 last:border-0">
                  {r.map((cell, cIdx) => (
                    <td key={cIdx} className="px-3 py-2 text-[#273043]">
                      {renderInline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Headings
    if (trimmed.startsWith("### ")) {
      blocks.push(
        <h4
          key={keyCounter++}
          className="mt-3 mb-1 font-[family-name:var(--font-display)] text-sm font-bold text-[#0B0F19]"
        >
          {renderInline(trimmed.slice(4))}
        </h4>
      );
      i++;
      continue;
    }
    if (trimmed.startsWith("## ")) {
      blocks.push(
        <h3
          key={keyCounter++}
          className="mt-3 mb-1.5 font-[family-name:var(--font-display)] text-[15px] font-bold text-[#0B0F19]"
        >
          {renderInline(trimmed.slice(3))}
        </h3>
      );
      i++;
      continue;
    }
    if (trimmed.startsWith("# ")) {
      blocks.push(
        <h2
          key={keyCounter++}
          className="mt-3 mb-1.5 font-[family-name:var(--font-display)] text-base font-bold text-[#0B0F19]"
        >
          {renderInline(trimmed.slice(2))}
        </h2>
      );
      i++;
      continue;
    }

    // Consecutive key-value bullets -> structured KV telemetry card
    if (trimmed.startsWith("- ")) {
      const kvEntries: Array<[string, string]> = [];
      let j = i;
      while (j < lines.length) {
        const t = lines[j].trim();
        const m = t.match(/^-\s+([a-zA-Z0-9_ ]{2,28}):\s+(.+)$/);
        if (!m || m[1].toLowerCase() === "sources") break;
        kvEntries.push([m[1].trim(), m[2].trim()]);
        j++;
      }
      if (kvEntries.length >= 2) {
        blocks.push(
          <div key={keyCounter++} className="my-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {kvEntries.map(([k, v], idx) => (
              <div
                key={idx}
                className={cn(
                  "rounded-lg border border-slate-900/8 bg-[#F9FAFB] px-2.5 py-2",
                  (v.length > 48 || k.toLowerCase().includes("reason")) && "sm:col-span-2"
                )}
              >
                <div className="font-mono text-[10px] font-semibold uppercase tracking-wide text-[#4E596E]">
                  {k.replace(/_/g, " ")}
                </div>
                <div className="mt-0.5 text-xs text-[#0B0F19]">{renderKvValue(k, v)}</div>
              </div>
            ))}
          </div>
        );
        i = j;
        continue;
      }
    }

    // Ordered or bulleted lists
    if (trimmed.startsWith("- ") || /^\d+\.\s/.test(trimmed)) {
      const ordered = /^\d+\.\s/.test(trimmed);
      const items: string[] = [];
      while (
        i < lines.length &&
        (ordered ? /^\d+\.\s/.test(lines[i].trim()) : lines[i].trim().startsWith("- "))
      ) {
        const raw = lines[i].trim();
        items.push(ordered ? raw.replace(/^\d+\.\s/, "") : raw.slice(2));
        i++;
      }
      const ListTag = ordered ? "ol" : "ul";
      blocks.push(
        <ListTag
          key={keyCounter++}
          className={cn(
            "my-2 space-y-1.5 pl-5 text-[13px] leading-relaxed text-[#273043]",
            ordered ? "list-decimal" : "list-disc"
          )}
        >
          {items.map((item, idx) => {
            const srcMatch = item.match(/^Sources:\s*(.+)$/i);
            if (srcMatch) {
              const parts = srcMatch[1]
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean);
              return (
                <li key={idx} className="flex flex-wrap items-center gap-1.5 list-none -ml-5 pt-1">
                  <strong className="text-xs text-[#0B0F19]">Sources:</strong>
                  {parts.map((u, uIdx) =>
                    u.startsWith("http") ? (
                      <a
                        key={uIdx}
                        href={u}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="rounded border border-[#2563EB]/25 bg-[#EFF6FF] px-2 py-0.5 font-mono text-[11px] text-[#1D4ED8] hover:underline"
                      >
                        {u}
                      </a>
                    ) : (
                      <code
                        key={uIdx}
                        className="rounded border border-slate-900/10 bg-[#F9FAFB] px-2 py-0.5 font-mono text-[11px] text-[#0B0F19]"
                      >
                        {u}
                      </code>
                    )
                  )}
                </li>
              );
            }
            return <li key={idx}>{renderInline(item)}</li>;
          })}
        </ListTag>
      );
      continue;
    }

    // Standard paragraph (join adjacent plain lines cleanly)
    const paraLines: string[] = [];
    while (i < lines.length) {
      const t = lines[i].trim();
      if (
        !t ||
        t.startsWith("#") ||
        t.startsWith("- ") ||
        t.startsWith("|") ||
        /^\d+\.\s/.test(t)
      ) {
        break;
      }
      paraLines.push(t);
      i++;
    }
    blocks.push(
      <p key={keyCounter++} className="my-1.5 text-[13px] leading-relaxed text-[#273043] first:mt-0 last:mb-0">
        {paraLines.map((line, idx) => (
          <React.Fragment key={idx}>
            {idx > 0 && <br />}
            {renderInline(line)}
          </React.Fragment>
        ))}
      </p>
    );
  }

  return <div className={cn("space-y-1", className)}>{blocks}</div>;
}
