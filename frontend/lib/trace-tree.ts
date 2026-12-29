import type { Span } from "@/lib/trace-detail";

export type TreeRow = { span: Span; depth: number };

/**
 * The spans as the lines of a tree: every parent before its children, and siblings by start time.
 * Spans can come in any order. One whose parent has not arrived goes under the root (API_CONTRACTS
 * §7), or at the top when there is no root yet.
 */
export function toTreeRows(spans: Span[], rootId: string | null): TreeRow[] {
  const ordered = spans.toSorted(byStart);
  const known = new Set(spans.map((span) => span.span_id));
  const root = rootId !== null && known.has(rootId) ? rootId : null;
  const parentOf = ({ span_id: id, parent_span_id: parent }: Span): string | null => {
    if (id === root) return null;
    return parent !== null && known.has(parent) ? parent : root;
  };
  const children = new Map<string | null, Span[]>();
  for (const span of ordered) {
    const parent = parentOf(span);
    const siblings = children.get(parent);
    if (siblings) siblings.push(span);
    else children.set(parent, [span]);
  }

  const rows: TreeRow[] = [];
  const visited = new Set<string>();
  // A stack and not recursion, because a trace can be deeper than the call stack.
  const visit = (tops: Span[]) => {
    const pending = tops.toReversed().map((span): TreeRow => ({ span, depth: 0 }));
    for (let row = pending.pop(); row; row = pending.pop()) {
      const { span, depth } = row;
      if (visited.has(span.span_id)) continue;
      visited.add(span.span_id);
      rows.push(row);
      for (const child of (children.get(span.span_id) ?? []).toReversed()) {
        pending.push({ span: child, depth: depth + 1 });
      }
    }
  };
  visit(children.get(null) ?? []);
  // Spans that are parents of each other hang from nothing. They are shown, never lost.
  for (const span of ordered) if (!visited.has(span.span_id)) visit([span]);
  return rows;
}

/** Start and length of a span, as percentages of the time that all of them take. */
export function toTimeline(spans: Span[]): (span: Span) => { left: number; width: number } {
  let start = Infinity;
  let end = -Infinity;
  for (const span of spans) {
    start = Math.min(start, startOf(span));
    end = Math.max(end, startOf(span) + span.duration_ms);
  }
  const length = end - start;
  return (span) =>
    length > 0
      ? { left: ((startOf(span) - start) / length) * 100, width: (span.duration_ms / length) * 100 }
      : { left: 0, width: 100 };
}

const startOf = (span: Span) => Date.parse(span.start_time);

// The API always writes the same format in UTC, so the order of the text is that of the times. A
// `Date` would lose the microseconds.
function byStart(a: Span, b: Span): number {
  if (a.start_time !== b.start_time) return a.start_time < b.start_time ? -1 : 1;
  return a.span_id < b.span_id ? -1 : 1;
}
