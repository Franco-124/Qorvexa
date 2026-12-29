import { useQuery } from "@tanstack/react-query";

import { useProject } from "@/components/project-provider";
import type { TraceSummary } from "@/lib/analytics";
import { api } from "@/lib/api";

/** API_CONTRACTS §7. */
export type TraceDetail = TraceSummary & {
  root_span_id: string | null;
  metadata: Record<string, unknown>;
};

export type SpanUsage = {
  input_tokens: number | null;
  output_tokens: number | null;
  cached_input_tokens: number | null;
  cache_write_input_tokens: number | null;
  reasoning_tokens: number | null;
};

export type SpanCost = {
  amount: string | null;
  currency: string | null;
  source: string;
  reason: string | null;
  pricing_record_id: string | null;
};

export type Span = {
  span_id: string;
  parent_span_id: string | null;
  orphan: boolean;
  kind: string;
  name: string;
  status: string;
  error: { type: string; message: string | null } | null;
  start_time: string;
  duration_ms: number;
  agent_name: string | null;
  workflow_name: string | null;
  provider: string | null;
  model: string | null;
  usage: SpanUsage | null;
  cost: SpanCost | null;
  metadata: Record<string, unknown>;
  /** Only when the SDK and the project both allow it (ADR 0008). */
  content: Record<string, unknown> | null;
};

export type TraceEvent = {
  event_id: string;
  span_id: string | null;
  name: string;
  timestamp: string;
  attributes: Record<string, unknown>;
};

/** A trace of the open project with its spans and events. */
export function useTrace(traceId: string) {
  const { project } = useProject();
  const projectId = project?.id ?? "";
  return useQuery({
    queryKey: ["trace", projectId, traceId],
    queryFn: async ({ signal }) => {
      const path = `/traces/${encodeURIComponent(traceId)}`;
      const query = new URLSearchParams({ project_id: projectId });
      const [trace, { data: spans, events }] = await Promise.all([
        api<TraceDetail>(`${path}?${query}`, { signal }),
        api<{ data: Span[]; events: TraceEvent[] }>(`${path}/spans?${query}`, { signal }),
      ]);
      return { trace, spans, events };
    },
    enabled: project !== null,
  });
}
