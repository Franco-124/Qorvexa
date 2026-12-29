import { CostValue } from "@/components/cost-value";
import { totalTokens, type TraceSummary } from "@/lib/analytics";
import { formatCount, formatDateTime, formatDuration, UNKNOWN } from "@/lib/format";
import { cn } from "@/lib/utils";

const COLUMNS = ["Trace", "Status", "Agent", "Duration", "Tokens", "Cost", "Started"];

export function RecentTraces({ traces }: { traces: TraceSummary[] }) {
  return (
    <section aria-label="Recent traces" className="rounded-lg border bg-card">
      <h2 className="p-4 pb-2 text-sm font-medium">Recent traces</h2>
      <div className="relative overflow-x-auto">
        <table className="w-full text-left text-sm whitespace-nowrap">
          <thead className="text-xs text-muted-foreground">
            <tr>
              {COLUMNS.map((column) => (
                <th key={column} scope="col" className="px-4 py-2 font-normal">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {traces.map((trace) => (
              <tr key={trace.trace_id} className="border-t">
                <td className="max-w-64 truncate px-4 py-2">{trace.name ?? trace.trace_id}</td>
                <td
                  className={cn("px-4 py-2", trace.status === "error" && "text-destructive")}
                >
                  {trace.status}
                </td>
                <td className="px-4 py-2">{trace.agent_name ?? UNKNOWN}</td>
                <td className="px-4 py-2">{formatDuration(trace.duration_ms)}</td>
                <td className="px-4 py-2">{formatCount(totalTokens(trace.tokens))}</td>
                <td className="px-4 py-2">
                  <CostValue cost={trace.cost} />
                </td>
                <td className="px-4 py-2 text-muted-foreground">
                  {formatDateTime(trace.start_time)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
