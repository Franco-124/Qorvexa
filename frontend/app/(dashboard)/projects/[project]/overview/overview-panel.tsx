"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { CostValue, costNotes } from "@/components/cost-value";
import { useProject } from "@/components/project-provider";
import { StatTile } from "@/components/stat-tile";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";
import { totalTokens, type Overview } from "@/lib/analytics";
import { formatCount, formatDuration, formatPercent } from "@/lib/format";
import { projectPath } from "@/lib/project-path";
import { useProjectData } from "@/lib/use-project-data";
import { cn } from "@/lib/utils";

import { Distribution } from "./distribution";
import { OverviewCharts } from "./overview-charts";
import { RecentTraces } from "./recent-traces";

export function OverviewPanel() {
  const { data, error, isPlaceholderData, refetch } = useProjectData<Overview>("/analytics/overview");
  const search = useSearchParams();
  const { project } = useProject();
  const tracesHref = `${projectPath(project?.slug ?? "", "traces")}?${search}`;
  if (error) return <ErrorNotice error={error} onRetry={() => void refetch()} />;
  if (!data) return <LoadingNotice />;
  if (data.totals.requests === 0 && data.totals.traces === 0) return <NoData />;
  return (
    <div
      aria-busy={isPlaceholderData}
      className={cn("space-y-4 transition-opacity", isPlaceholderData && "opacity-60")}
    >
      <Totals totals={data.totals} />
      {data.totals.requests > 0 && <OverviewCharts series={data.series} />}
      {data.totals.requests > 0 && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Distribution
            title="Cost by provider"
            rows={data.by_provider.map((row) => ({ ...row, key: row.provider, name: row.provider }))}
          />
          <Distribution
            title="Cost by model"
            rows={data.by_model.map((row) => ({
              ...row,
              key: JSON.stringify([row.provider, row.model]),
              name: row.model,
              detail: row.provider,
            }))}
          />
        </div>
      )}
      <RecentTraces traces={data.recent_traces} allHref={tracesHref} />
    </div>
  );
}

function Totals({ totals }: { totals: Overview["totals"] }) {
  const { cost, tokens, latency_ms: latency } = totals;
  const unknown = tokens.unknown_count;
  return (
    <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <StatTile label="Total cost" note={costNotes(cost).join(", ")}>
        <CostValue cost={cost} />
      </StatTile>
      <StatTile
        label="Total tokens"
        note={
          `${formatCount(tokens.input)} input, ${formatCount(tokens.output)} output` +
          (unknown > 0 ? `, ${formatCount(unknown)} without usage` : "")
        }
      >
        {formatCount(totalTokens(tokens))}
      </StatTile>
      <StatTile label="LLM requests" note={`${formatCount(totals.traces)} traces`}>
        {formatCount(totals.requests)}
      </StatTile>
      <StatTile label="Error rate">{formatPercent(totals.error_rate)}</StatTile>
      <StatTile label="Average latency">{formatDuration(latency.avg)}</StatTile>
      <StatTile label="P50 latency">{formatDuration(latency.p50)}</StatTile>
      <StatTile label="P95 latency">{formatDuration(latency.p95)}</StatTile>
      <StatTile label="P99 latency">{formatDuration(latency.p99)}</StatTile>
    </dl>
  );
}

function NoData() {
  return (
    <EmptyNotice title="No data in this range">
      Choose a longer range or remove a filter. To send the first trace, create a key in{" "}
      <Link href="/settings/api-keys" className="text-primary underline">
        API keys
      </Link>
      .
    </EmptyNotice>
  );
}
