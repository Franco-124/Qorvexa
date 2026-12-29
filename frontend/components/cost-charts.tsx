"use client";

import { TimeChart } from "@/components/time-chart";
import { ErrorNotice } from "@/components/ui/notice";
import type { CostSeries } from "@/lib/analytics";
import { formatMoney } from "@/lib/format";
import { useProjectData } from "@/lib/use-project-data";

const SHOWN = 6;

/** The cost over time of the most expensive groups, one chart each, all with the same scale. */
export function CostCharts({ groupBy }: { groupBy: "model" | "agent" | "workflow" }) {
  const { data, error, refetch } = useProjectData<CostSeries>(
    "/analytics/costs",
    `group_by=${groupBy}`,
  );
  if (error) return <ErrorNotice error={error} onRetry={() => void refetch()} />;
  const groups = (data?.groups ?? []).filter(({ total }) => Number(total.amount) > 0);
  const shown = groups.slice(0, SHOWN);
  if (shown.length === 0) return null;
  const max = Math.max(...shown.flatMap(({ series }) => series.map(({ cost }) => Number(cost))));
  return (
    <section aria-label="Cost over time" className="space-y-3">
      <h2 className="text-sm font-medium">
        Cost over time
        {groups.length > SHOWN && (
          <span className="ml-2 font-normal text-muted-foreground">
            The {SHOWN} with the highest cost
          </span>
        )}
      </h2>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {shown.map(({ group, series }) => (
          <TimeChart
            key={JSON.stringify(group)}
            title={group ?? `Calls without ${groupBy === "agent" ? "an" : "a"} ${groupBy}`}
            max={max}
            formatTick={(value) => formatMoney(String(value))}
            points={series.map(({ t, cost }) => ({
              t,
              value: cost === null ? null : Number(cost),
              label: cost === null ? "Cost unavailable" : formatMoney(cost),
            }))}
          />
        ))}
      </div>
    </section>
  );
}
