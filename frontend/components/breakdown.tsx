"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import type { ReactNode } from "react";

import { CostCharts } from "@/components/cost-charts";
import { CostValue } from "@/components/cost-value";
import { useProject } from "@/components/project-provider";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";
import { totalTokens, type AgentRow, type ModelRow, type WorkflowRow } from "@/lib/analytics";
import { formatCount, formatDuration, formatMoney, formatPercent, UNKNOWN } from "@/lib/format";
import { projectPath } from "@/lib/project-path";
import { useProjectData } from "@/lib/use-project-data";
import { cn } from "@/lib/utils";

type Column<Row> = { label: string; cell: (row: Row) => ReactNode };
type Named = ModelRow | AgentRow | WorkflowRow;

type BreakdownProps<Row> = {
  path: string;
  groupBy: "model" | "agent" | "workflow";
  name: (row: Row) => string;
  /** What chooses the traces of a row. */
  filters: (row: Row) => Record<string, string>;
  columns: Column<Row>[];
  empty: string;
};

/** One row per model, agent or workflow, and the cost over time of the most expensive ones. */
function Breakdown<Row extends Named>(props: BreakdownProps<Row>) {
  const { path, groupBy, name, filters, columns, empty } = props;
  const { data, error, isPlaceholderData, refetch } = useProjectData<{ data: Row[] }>(path);
  const { project } = useProject();
  const search = useSearchParams();
  if (error) return <ErrorNotice error={error} onRetry={() => void refetch()} />;
  if (!data) return <LoadingNotice />;
  if (data.data.length === 0) {
    return <EmptyNotice title="Nothing in this range">{empty}</EmptyNotice>;
  }
  const tracesOf = (row: Row) => {
    const query = new URLSearchParams(search);
    for (const [key, value] of Object.entries(filters(row))) query.set(key, value);
    return `${projectPath(project?.slug ?? "", "traces")}?${query}`;
  };
  const all = [...columns, ...commonColumns(groupBy === "model" ? "request" : "execution")];
  return (
    <div
      aria-busy={isPlaceholderData}
      className={cn("space-y-4 transition-opacity", isPlaceholderData && "opacity-60")}
    >
      <CostCharts groupBy={groupBy} />
      <div className="relative overflow-x-auto rounded-lg border bg-card">
        <table className="w-full text-left text-sm whitespace-nowrap">
          <thead className="text-xs text-muted-foreground">
            <tr>
              {["Name", ...all.map(({ label }) => label)].map((label) => (
                <th key={label} scope="col" className="px-4 py-2 font-normal">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.data.map((row) => (
              <tr key={JSON.stringify(filters(row))} className="border-t">
                <td className="max-w-64 truncate px-4 py-2" title={name(row)}>
                  <Link
                    href={tracesOf(row)}
                    className="underline decoration-border underline-offset-4 outline-none hover:decoration-primary focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {name(row)}
                  </Link>
                </td>
                {all.map(({ label, cell }) => (
                  <td key={label} className="max-w-64 truncate px-4 py-2">
                    {cell(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function commonColumns(unit: "request" | "execution"): Column<Named>[] {
  return [
    { label: "Total cost", cell: (row) => <CostValue cost={row.cost} /> },
    { label: `Cost per ${unit}`, cell: (row) => costPerUnit(row) },
    { label: "Tokens", cell: (row) => formatCount(totalTokens(row.tokens)) },
    { label: "Average latency", cell: (row) => formatDuration(row.latency_ms.avg) },
    { label: "P95 latency", cell: (row) => formatDuration(row.latency_ms.p95) },
    { label: "Error rate", cell: (row) => formatPercent(row.error_rate) },
  ];
}

/** It is as complete as the total it comes from. */
function costPerUnit({ cost, cost_per_execution: amount }: Named): ReactNode {
  return amount === null ? UNKNOWN : `${cost.complete ? "" : "≥ "}${formatMoney(amount)}`;
}

export function ModelBreakdown() {
  return (
    <Breakdown<ModelRow>
      path="/analytics/models"
      groupBy="model"
      name={(row) => row.model}
      filters={({ provider, model }) => ({ provider, model })}
      columns={[
        { label: "Provider", cell: (row) => row.provider },
        { label: "Requests", cell: (row) => formatCount(row.requests) },
      ]}
      empty="No LLM call was made in it with these filters."
    />
  );
}

export function AgentBreakdown() {
  return (
    <Breakdown<AgentRow>
      path="/analytics/agents"
      groupBy="agent"
      name={(row) => row.agent_name}
      filters={(row) => ({ agent: row.agent_name })}
      columns={[{ label: "Executions", cell: (row) => formatCount(row.executions) }]}
      empty="Agents appear here when their spans have an agent name."
    />
  );
}

export function WorkflowBreakdown() {
  return (
    <Breakdown<WorkflowRow>
      path="/analytics/workflows"
      groupBy="workflow"
      name={(row) => row.workflow_name}
      filters={(row) => ({ workflow: row.workflow_name })}
      columns={[
        { label: "Executions", cell: (row) => formatCount(row.executions) },
        { label: "Agents", cell: (row) => row.agents.join(", ") || UNKNOWN },
      ]}
      empty="Workflows appear here when their spans have a workflow name."
    />
  );
}
