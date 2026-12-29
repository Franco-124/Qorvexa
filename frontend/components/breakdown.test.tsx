import { render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectProvider } from "@/components/project-provider";
import { QueryProvider } from "@/components/query-provider";
import { api } from "@/lib/api";
import { location } from "@/test/navigation";

import { AgentBreakdown, ModelBreakdown, WorkflowBreakdown } from "./breakdown";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const COST = { currency: "USD", unavailable_count: 0, estimated_count: 0, complete: true };
const ROW = {
  cost: { ...COST, amount: "6.0000000000", unavailable_count: 3, complete: false },
  cost_per_execution: "0.0033444444",
  tokens: { input: 900, output: 100, cached_input: 0, reasoning: null, unknown_count: 0 },
  latency_ms: { avg: 1180, p50: 940, p95: 3020.5, p99: 6100 },
  error_rate: 0.012,
};
const group = (name: string | null, amount: string | null) => ({
  group: name,
  total: { ...COST, amount },
  series: [{ t: "2026-12-14T12:00:00Z", cost: amount, unavailable_count: 0 }],
});

function show(page: ReactNode, rows: object[], groups: object[] = []) {
  vi.mocked(api).mockImplementation(async (path) => {
    if (path.startsWith("/projects")) return { data: [{ id: "p1", name: "Alpha", slug: "alpha" }] };
    return path.startsWith("/analytics/costs") ? { groups, omitted_groups: 0 } : { data: rows };
  });
  render(
    <QueryProvider>
      <ProjectProvider>{page}</ProjectProvider>
    </QueryProvider>,
  );
}

async function cells(name: string): Promise<Record<string, string | null>> {
  const link = await screen.findByRole("link", { name });
  const headers = screen.getAllByRole("columnheader").map((header) => header.textContent);
  const values = within(link.closest("tr") as HTMLElement).getAllByRole("cell");
  return Object.fromEntries(values.map((value, n) => [headers[n], value.textContent]));
}

describe("breakdowns", () => {
  beforeEach(() => {
    vi.mocked(api).mockReset();
    location.params = { project: "alpha" };
    location.search = "range=7d&sort=x";
  });

  it("shows a model with its share of everything", async () => {
    show(<ModelBreakdown />, [{ ...ROW, provider: "openai", model: "gpt", requests: 1800 }]);

    expect(await cells("gpt")).toEqual({
      Name: "gpt",
      Provider: "openai",
      Requests: "1,800",
      "Total cost": "≥ $6.00",
      "Cost per request": "≥ $0.00334",
      Tokens: "1,000",
      "Average latency": "1.18 s",
      "P95 latency": "3.02 s",
      "Error rate": "1.2%",
    });
    expect(screen.getByRole("link", { name: "gpt" })).toHaveAttribute(
      "href",
      "/projects/alpha/traces?range=7d&sort=x&provider=openai&model=gpt",
    );
  });

  it("does not show an unknown cost per execution as zero", async () => {
    const unknown = { ...ROW, cost: { ...ROW.cost, amount: null }, cost_per_execution: null };
    show(<AgentBreakdown />, [{ ...unknown, agent_name: "planner", executions: 2 }]);

    expect(await cells("planner")).toMatchObject({
      Executions: "2",
      "Total cost": "unavailable",
      "Cost per execution": "—",
    });
  });

  it("shows the agents of a workflow", async () => {
    show(<WorkflowBreakdown />, [
      { ...ROW, workflow_name: "triage", executions: 2, agents: ["planner", "writer"] },
    ]);

    expect(await cells("triage")).toMatchObject({ Agents: "planner, writer" });
  });

  it("charts the groups with a known cost, and names the calls without one", async () => {
    show(
      <AgentBreakdown />,
      [{ ...ROW, agent_name: "planner", executions: 2 }],
      [group("planner", "5"), group(null, "1"), group("local", null)],
    );
    await screen.findByRole("region", { name: "planner" });

    expect(screen.getByRole("region", { name: "Calls without an agent" })).toBeVisible();
    expect(screen.queryByRole("region", { name: "local" })).toBeNull();
    const paths = vi.mocked(api).mock.calls.map(([path]) => path);
    expect(paths.find((path) => path.startsWith("/analytics/costs"))).toContain("group_by=agent");
  });

  it("explains an empty page", async () => {
    show(<WorkflowBreakdown />, []);

    expect(await screen.findByText("Nothing in this range")).toBeVisible();
  });
});
