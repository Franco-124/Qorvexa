import { TimeChart, type ChartPoint } from "@/components/time-chart";
import type { OverviewPoint } from "@/lib/analytics";
import { formatCount, formatMoney } from "@/lib/format";

function toCost({ t, cost }: OverviewPoint): ChartPoint {
  // Only the height of the bar needs a number. The label keeps the exact text.
  return cost === null
    ? { t, value: null, label: "Cost unavailable" }
    : { t, value: Number(cost), label: formatMoney(cost) };
}

function toTokens({ t, tokens }: OverviewPoint): ChartPoint {
  const label = tokens === null ? "Usage unknown" : `${formatCount(tokens)} tokens`;
  return { t, value: tokens, label };
}

function toRequests({ t, requests, errors }: OverviewPoint): ChartPoint {
  return {
    t,
    value: requests,
    label: `${formatCount(requests)} ${requests === 1 ? "request" : "requests"}`,
    note: errors > 0 ? `${formatCount(errors)} failed` : undefined,
  };
}

export function OverviewCharts({ series }: { series: OverviewPoint[] }) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <TimeChart
        title="Cost over time"
        points={series.map(toCost)}
        formatTick={(value) => formatMoney(String(value))}
      />
      <TimeChart title="Tokens over time" points={series.map(toTokens)} formatTick={formatCount} />
      <TimeChart
        title="Requests over time"
        points={series.map(toRequests)}
        formatTick={formatCount}
      />
    </div>
  );
}
