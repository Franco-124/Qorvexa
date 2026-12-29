import { formatCount, formatMoney } from "@/lib/format";

type Row = { key: string; name: string; detail?: string; requests: number; cost: string | null };

const SHOWN = 8;

/** Names by cost, as bars. Those without a known cost say so instead of having an empty bar. */
export function Distribution({ title, rows }: { title: string; rows: Row[] }) {
  const largest = Math.max(...rows.map((row) => Number(row.cost ?? 0)));
  const hidden = rows.length - SHOWN;
  return (
    <section aria-label={title} className="min-w-0 space-y-3 rounded-lg border bg-card p-4">
      <h2 className="text-sm font-medium">{title}</h2>
      <ul className="space-y-3">
        {rows.slice(0, SHOWN).map(({ key, name, detail, requests, cost }) => (
          <li key={key} className="space-y-1 text-sm">
            <div className="flex items-baseline justify-between gap-4">
              <span className="min-w-0 truncate" title={name}>
                {name}
                {detail && <span className="ml-2 text-xs text-muted-foreground">{detail}</span>}
              </span>
              <span className="shrink-0">
                {cost === null ? "cost unavailable" : formatMoney(cost)}
                <span className="ml-2 text-xs text-muted-foreground">
                  {formatCount(requests)} {requests === 1 ? "request" : "requests"}
                </span>
              </span>
            </div>
            {cost !== null && largest > 0 && (
              <div
                aria-hidden
                className="h-1.5 rounded-r bg-chart"
                style={{ width: `${(Number(cost) / largest) * 100}%` }}
              />
            )}
          </li>
        ))}
      </ul>
      {hidden > 0 && <p className="text-xs text-muted-foreground">And {hidden} more</p>}
    </section>
  );
}
