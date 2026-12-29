import type { Span } from "@/lib/trace-detail";

/** A span that starts `second` seconds after noon. */
export function span(id: string, parent: string | null, second = 0, change: Partial<Span> = {}): Span {
  return {
    span_id: id,
    parent_span_id: parent,
    orphan: false,
    kind: "span",
    name: id,
    status: "success",
    error: null,
    start_time: `2026-12-15T12:00:${String(second).padStart(2, "0")}.000000Z`,
    duration_ms: 1000,
    agent_name: null,
    workflow_name: null,
    provider: null,
    model: null,
    usage: null,
    cost: null,
    metadata: {},
    content: null,
    ...change,
  };
}
