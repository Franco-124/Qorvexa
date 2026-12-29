import { CostValue } from "@/components/cost-value";
import { StatusText } from "@/components/status-text";
import { totalTokens, type TraceSummary } from "@/lib/analytics";
import { formatCount, formatDateTime, formatDuration, UNKNOWN } from "@/lib/format";

const COLUMNS = [
  "Trace",
  "Status",
  "Duration",
  "Cost",
  "Tokens",
  "Provider",
  "Agent",
  "Workflow",
  "Started",
];

export function TracesTable({ traces }: { traces: TraceSummary[] }) {
  return (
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
              <td className="max-w-64 truncate px-4 py-2" title={trace.trace_id}>
                {trace.name ?? trace.trace_id}
              </td>
              <td className="px-4 py-2">
                <StatusText status={trace.status} />
              </td>
              <td className="px-4 py-2">{formatDuration(trace.duration_ms)}</td>
              <td className="px-4 py-2">
                <CostValue cost={trace.cost} />
              </td>
              <td className="px-4 py-2">{formatCount(totalTokens(trace.tokens))}</td>
              <td className="px-4 py-2">{trace.providers.join(", ") || UNKNOWN}</td>
              <td className="max-w-48 truncate px-4 py-2">{trace.agent_name ?? UNKNOWN}</td>
              <td className="max-w-48 truncate px-4 py-2">{trace.workflow_name ?? UNKNOWN}</td>
              <td className="px-4 py-2 text-muted-foreground">
                {formatDateTime(trace.start_time)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
