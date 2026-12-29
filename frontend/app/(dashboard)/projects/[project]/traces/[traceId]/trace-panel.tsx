"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { CostValue, costNotes } from "@/components/cost-value";
import { useProject } from "@/components/project-provider";
import { StatTile } from "@/components/stat-tile";
import { StatusText } from "@/components/status-text";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";
import { totalTokens } from "@/lib/analytics";
import { ApiError } from "@/lib/api";
import { withParam } from "@/lib/filters";
import { formatCount, formatDateTime, formatDuration } from "@/lib/format";
import { projectPath } from "@/lib/project-path";
import { useTrace, type TraceDetail } from "@/lib/trace-detail";

import { Fields, JsonBlock } from "./fields";
import { SpanPanel } from "./span-panel";
import { SpanTree } from "./span-tree";

export function TracePanel({ traceId }: { traceId: string }) {
  const { project } = useProject();
  const { data, error, refetch } = useTrace(traceId);
  const search = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();

  if (error instanceof ApiError && error.status === 404) {
    return (
      <EmptyNotice title="Trace not found">
        It was deleted when its retention ended, or it is of another project.{" "}
        <Link href={projectPath(project?.slug ?? "", "traces")} className="text-primary underline">
          See all traces
        </Link>
      </EmptyNotice>
    );
  }
  if (error) return <ErrorNotice error={error} onRetry={() => void refetch()} />;
  if (!data) return <LoadingNotice />;

  const { trace, spans, events } = data;
  const wanted = search.get("span") ?? trace.root_span_id;
  const selected = spans.find((span) => span.span_id === wanted) ?? spans[0];
  return (
    <div className="space-y-4">
      <TraceHeader trace={trace} />
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <SpanTree
          spans={spans}
          rootId={trace.root_span_id}
          selectedId={selected?.span_id ?? null}
          onSelect={(id) =>
            router.replace(pathname + withParam(search, "span", id), { scroll: false })
          }
        />
        {selected && (
          <SpanPanel
            span={selected}
            events={events.filter((event) => event.span_id === selected.span_id)}
          />
        )}
      </div>
    </div>
  );
}

function TraceHeader({ trace }: { trace: TraceDetail }) {
  return (
    <>
      <div className="space-y-1">
        <h1 className="text-xl font-semibold break-words">{trace.name ?? "Unnamed trace"}</h1>
        <p className="font-mono text-xs break-all text-muted-foreground">{trace.trace_id}</p>
      </div>
      {trace.status === "incomplete" && (
        <p role="status" className="text-sm text-warning">
          The root span has not arrived yet, so this trace can still change.
        </p>
      )}
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Status" note={`${formatCount(trace.error_count)} failed ${trace.error_count === 1 ? "span" : "spans"}`}>
          <StatusText status={trace.status} />
        </StatTile>
        <StatTile label="Duration" note={formatDateTime(trace.start_time)}>
          {formatDuration(trace.duration_ms)}
        </StatTile>
        <StatTile label="Total cost" note={costNotes(trace.cost).join(", ")}>
          <CostValue cost={trace.cost} />
        </StatTile>
        <StatTile
          label="Total tokens"
          note={`${formatCount(trace.tokens.input)} input, ${formatCount(trace.tokens.output)} output`}
        >
          {formatCount(totalTokens(trace.tokens))}
        </StatTile>
      </dl>
      <section aria-label="Trace details" className="space-y-3 rounded-lg border bg-card p-4">
        <Fields
          fields={[
            ["Agent", trace.agent_name],
            ["Workflow", trace.workflow_name],
            ["Environment", trace.environment],
            ["Providers", trace.providers.join(", ") || null],
            ["Spans", formatCount(trace.span_count)],
            ["LLM calls", formatCount(trace.llm_call_count)],
          ]}
        />
        <JsonBlock title="Metadata" value={trace.metadata} />
      </section>
    </>
  );
}
