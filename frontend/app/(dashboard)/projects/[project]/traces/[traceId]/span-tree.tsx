import { useMemo } from "react";

import { formatDuration } from "@/lib/format";
import type { Span } from "@/lib/trace-detail";
import { toTimeline, toTreeRows } from "@/lib/trace-tree";
import { cn } from "@/lib/utils";

/** Deeper spans stop moving right, so that their names stay on screen. */
const MAX_INDENT = 12;

type SpanTreeProps = {
  spans: Span[];
  rootId: string | null;
  selectedId: string | null;
  onSelect: (spanId: string) => void;
};

/** The spans as a tree, each with its place in the time of the trace. */
export function SpanTree({ spans, rootId, selectedId, onSelect }: SpanTreeProps) {
  const rows = useMemo(() => toTreeRows(spans, rootId), [spans, rootId]);
  const place = useMemo(() => toTimeline(spans), [spans]);
  return (
    <section aria-label="Spans" className="min-w-0 rounded-lg border bg-card py-2">
      <h2 className="px-4 py-2 text-sm font-medium">Spans</h2>
      <ol className="max-h-[70vh] overflow-y-auto">
        {rows.map(({ span, depth }) => {
          const { left, width } = place(span);
          const failed = span.status === "error";
          return (
            <li key={span.span_id}>
              <button
                type="button"
                aria-pressed={span.span_id === selectedId}
                onClick={() => onSelect(span.span_id)}
                className="grid w-full grid-cols-[minmax(0,1fr)_4.5rem_30%] items-center gap-3 px-4 py-1.5 text-left text-sm outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset aria-pressed:bg-accent"
              >
                <span
                  className="flex min-w-0 items-baseline gap-2"
                  style={{ paddingLeft: `${Math.min(depth, MAX_INDENT) * 0.875}rem` }}
                >
                  <span className="sr-only">Level {depth + 1}:</span>
                  <span className="truncate" title={span.name}>
                    {span.name}
                  </span>
                  <span className="shrink-0 text-xs text-muted-foreground">{span.kind}</span>
                  {failed && <span className="shrink-0 text-xs text-destructive">error</span>}
                  {span.orphan && <span className="shrink-0 text-xs text-warning">orphan</span>}
                </span>
                <span className="text-right text-xs text-muted-foreground">
                  {formatDuration(span.duration_ms)}
                </span>
                <span aria-hidden className="relative h-2">
                  <span
                    className={cn(
                      "absolute inset-y-0 min-w-0.5 rounded-sm",
                      failed ? "bg-destructive" : "bg-chart",
                    )}
                    style={{ left: `min(${left}%, 100% - 2px)`, width: `${width}%` }}
                  />
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
