"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatDateTime } from "@/lib/format";

/** One bucket. `value` is `null` when it is not known, and then it has no bar. */
export type ChartPoint = { t: string; value: number | null; label: string; note?: string };

const AXIS = { fontSize: 11, fill: "var(--muted-foreground)" };
const HOUR = new Intl.DateTimeFormat("en", { hour: "2-digit", minute: "2-digit", hour12: false });
const DAY = new Intl.DateTimeFormat("en", { month: "short", day: "numeric" });
const ONE_DAY = 86_400_000;

/** One measure over time, as columns. The same values are in a table below it. */
export function TimeChart({
  title,
  points,
  formatTick,
  max,
}: {
  title: string;
  points: ChartPoint[];
  formatTick: (value: number) => string;
  /** The top of the scale, to compare several charts. Without it, the largest value. */
  max?: number;
}) {
  const length = Date.parse(points.at(-1)?.t ?? "") - Date.parse(points[0]?.t ?? "");
  const time = length > ONE_DAY ? DAY : HOUR;
  return (
    <section aria-label={title} className="min-w-0 space-y-3 rounded-lg border bg-card p-4">
      <h2 className="text-sm font-medium">{title}</h2>
      <div className="h-44">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={points} margin={{ top: 4, right: 0, bottom: 0, left: 0 }} barCategoryGap={1}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="t"
              tickFormatter={(value: string) => time.format(new Date(value))}
              tick={AXIS}
              tickLine={false}
              axisLine={{ stroke: "var(--border)" }}
              minTickGap={32}
            />
            <YAxis
              tickFormatter={formatTick}
              tick={AXIS}
              tickLine={false}
              axisLine={false}
              width="auto"
              domain={[0, max ?? "auto"]}
              tickCount={4}
              niceTicks="snap125"
            />
            <Tooltip
              cursor={{ fill: "var(--accent)", stroke: "none" }}
              isAnimationActive={false}
              content={({ active, payload }) => {
                const point = payload?.[0]?.payload as ChartPoint | undefined;
                return active && point ? <PointCard point={point} /> : null;
              }}
            />
            <Bar
              dataKey="value"
              fill="var(--chart)"
              maxBarSize={24}
              radius={[3, 3, 0, 0]}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <PointTable title={title} points={points} />
    </section>
  );
}

function PointCard({ point }: { point: ChartPoint }) {
  return (
    <div className="rounded-md border bg-popover px-3 py-2 text-xs shadow-lg">
      <p className="text-sm font-semibold">{point.label}</p>
      {point.note && <p>{point.note}</p>}
      <p className="text-muted-foreground">{formatDateTime(point.t)}</p>
    </div>
  );
}

function PointTable({ title, points }: { title: string; points: ChartPoint[] }) {
  return (
    <details className="text-xs">
      <summary className="cursor-pointer text-muted-foreground">Show as a table</summary>
      <div className="relative mt-2 max-h-48 overflow-auto">
        <table className="w-full text-left">
          <caption className="sr-only">{title}</caption>
          <thead className="text-muted-foreground">
            <tr>
              <th scope="col" className="py-1 font-normal">
                From
              </th>
              <th scope="col" className="py-1 text-right font-normal">
                Value
              </th>
            </tr>
          </thead>
          <tbody>
            {points.map((point) => (
              <tr key={point.t} className="border-t">
                <td className="py-1">{formatDateTime(point.t)}</td>
                <td className="py-1 text-right">
                  {point.label}
                  {point.note && ` (${point.note})`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
