import { StatusText } from "@/components/status-text";
import { formatCount, formatDateTime, formatDuration, formatPrice } from "@/lib/format";
import type { Span, SpanCost, SpanUsage, TraceEvent } from "@/lib/trace-detail";

import { Fields, JsonBlock } from "./fields";

const REASONS: Record<string, string | undefined> = {
  unknown_model: "no price for this model",
  missing_usage: "the provider did not report the usage",
  missing_price_dimension: "a price of this model is missing",
};

/** Everything that is known about one span. */
export function SpanPanel({ span, events }: { span: Span; events: TraceEvent[] }) {
  return (
    <section aria-label="Selected span" className="min-w-0 space-y-4 rounded-lg border bg-card p-4">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="min-w-0 font-medium break-words">{span.name}</h2>
        <span className="shrink-0 text-sm">
          <StatusText status={span.status} />
        </span>
      </div>
      {span.error && (
        <div className="space-y-1 rounded-md border border-destructive p-3 text-sm">
          <p className="font-medium text-destructive">{span.error.type}</p>
          {span.error.message && (
            <p className="break-words whitespace-pre-wrap">{span.error.message}</p>
          )}
        </div>
      )}
      {span.orphan && (
        <p className="text-sm text-warning">Its parent has not arrived, so its place is not known.</p>
      )}
      <Fields
        fields={[
          ["Kind", span.kind],
          ["Provider", span.provider],
          ["Model", span.model],
          ["Agent", span.agent_name],
          ["Workflow", span.workflow_name],
          ["Started", formatDateTime(span.start_time)],
          ["Duration", formatDuration(span.duration_ms)],
          ["Cost", span.cost && costText(span.cost)],
          ...usageFields(span.usage),
          ["Span ID", span.span_id],
        ]}
      />
      <JsonBlock title="Metadata" value={span.metadata} />
      <JsonBlock title="Content" value={span.content} />
      {events.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-medium">Events</h3>
          <ol className="space-y-3">
            {events.map((event) => (
              <li key={event.event_id} className="space-y-1 text-sm">
                <p>
                  {event.name}
                  <span className="ml-2 text-xs text-muted-foreground">
                    {formatDuration(Date.parse(event.timestamp) - Date.parse(span.start_time))} after
                    the start
                  </span>
                </p>
                <JsonBlock title="Attributes" value={event.attributes} />
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}

/** The exact amount and where it comes from. An unknown one has a reason, never a zero. */
function costText({ amount, source, reason }: SpanCost): string {
  const why = reason && (REASONS[reason] ?? reason);
  const notes = [amount === null ? null : source.replaceAll("_", " "), why].filter(Boolean);
  const text = amount === null ? "unavailable" : formatPrice(amount);
  return notes.length > 0 ? `${text} (${notes.join(": ")})` : text;
}

function usageFields(usage: SpanUsage | null): [string, string | null][] {
  if (!usage) return [];
  const known = (value: number | null) => (value === null ? "not reported" : formatCount(value));
  return [
    ["Input tokens", known(usage.input_tokens)],
    ["Cached input", known(usage.cached_input_tokens)],
    ["Cache write", known(usage.cache_write_input_tokens)],
    ["Output tokens", known(usage.output_tokens)],
    ["Reasoning", known(usage.reasoning_tokens)],
  ];
}
