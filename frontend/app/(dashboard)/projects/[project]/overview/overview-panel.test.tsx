import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectProvider } from "@/components/project-provider";
import { QueryProvider } from "@/components/query-provider";
import type { Overview } from "@/lib/analytics";
import { api, ApiError } from "@/lib/api";
import { location } from "@/test/navigation";

import { OverviewPanel } from "./overview-panel";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const COST = {
  amount: "18.4200000000",
  currency: "USD",
  unavailable_count: 3,
  estimated_count: 0,
  complete: false,
};
const TOKENS = { input: 900, output: 100, cached_input: 0, reasoning: null, unknown_count: 1 };
const OVERVIEW: Overview = {
  range: { from: "2026-12-14T12:00:00Z", to: "2026-12-15T12:00:00Z", interval: "30m" },
  totals: {
    cost: COST,
    tokens: TOKENS,
    requests: 48,
    traces: 7,
    latency_ms: { avg: 1180.4, p50: 940, p95: 3020.5, p99: 6100 },
    error_rate: 0.0208,
  },
  series: [
    { t: "2026-12-14T12:00:00Z", cost: "0.2610000000", tokens: 25_000, requests: 48, errors: 1 },
    { t: "2026-12-14T12:30:00Z", cost: null, tokens: null, requests: 1, errors: 0 },
    { t: "2026-12-14T13:00:00Z", cost: "0.0000000000", tokens: 0, requests: 0, errors: 0 },
  ],
  by_provider: [{ provider: "openai", requests: 48, cost: "18.4200000000" }],
  by_model: [
    { provider: "openai", model: "big", requests: 45, cost: "18.4200000000" },
    { provider: "own", model: "local", requests: 3, cost: null },
  ],
  recent_traces: [
    {
      trace_id: "0af7651916cd43dd8448eb211c80319c",
      name: "support",
      status: "error",
      agent_name: "planner",
      workflow_name: null,
      environment: null,
      start_time: "2026-12-15T11:00:00Z",
      duration_ms: 2500,
      span_count: 3,
      llm_call_count: 1,
      error_count: 1,
      providers: ["own"],
      tokens: { ...TOKENS, input: null, output: null },
      cost: { ...COST, amount: null },
    },
  ],
};

function show(answer: () => Promise<unknown>) {
  vi.mocked(api).mockImplementation((path) =>
    path.startsWith("/projects")
      ? Promise.resolve({ data: [{ id: "p1", name: "Alpha", slug: "alpha" }] })
      : answer(),
  );
  render(
    <QueryProvider>
      <ProjectProvider>
        <OverviewPanel />
      </ProjectProvider>
    </QueryProvider>,
  );
}

const tile = (label: string) => screen.getByText(label).parentElement as HTMLElement;

describe("OverviewPanel", () => {
  beforeEach(() => {
    location.pathname = "/projects/alpha/overview";
    location.params = { project: "alpha" };
    location.search = "range=7d&agent=planner";
  });

  it("asks for the project, the range and the filters of the address", async () => {
    show(async () => OVERVIEW);
    await screen.findByText("Total cost");

    const paths = vi.mocked(api).mock.calls.map(([path]) => path);
    const query = new URLSearchParams(
      paths.find((path) => path.startsWith("/analytics/overview"))?.split("?")[1],
    );
    expect(query.get("project_id")).toBe("p1");
    expect(query.get("agent")).toBe("planner");
    const length = Date.parse(query.get("to") ?? "") - Date.parse(query.get("from") ?? "");
    expect(length).toBe(7 * 24 * 3_600_000);
  });

  it("shows the totals and what is missing from them", async () => {
    show(async () => OVERVIEW);
    await screen.findByText("Total cost");

    expect(tile("Total cost")).toHaveTextContent("≥ $18.423 calls without a known cost");
    expect(tile("Total tokens")).toHaveTextContent("1,000900 input, 100 output, 1 without usage");
    expect(tile("LLM requests")).toHaveTextContent("487 traces");
    expect(tile("Error rate")).toHaveTextContent("2.1%");
    expect(tile("P95 latency")).toHaveTextContent("3.02 s");
  });

  it("never shows an unknown cost as zero", async () => {
    show(async () => OVERVIEW);
    const models = await screen.findByRole("region", { name: "Cost by model" });
    const traces = screen.getByRole("region", { name: "Recent traces" });

    expect(within(models).getByText("cost unavailable")).toBeVisible();
    expect(within(traces).getByText("unavailable")).toBeVisible();
    expect(within(models).queryByText(/\$0/)).toBeNull();
    expect(within(traces).queryByText(/\$0/)).toBeNull();
  });

  it("has the values of every chart in a table", async () => {
    show(async () => OVERVIEW);
    const values = async (title: string) =>
      within(await screen.findByRole("table", { name: title, hidden: true }))
        .getAllByRole("row", { hidden: true })
        .slice(1)
        .map((row) => row.lastElementChild?.textContent);

    expect(await values("Cost over time")).toEqual(["$0.261", "Cost unavailable", "$0.00"]);
    expect(await values("Tokens over time")).toEqual(["25K tokens", "Usage unknown", "0 tokens"]);
    expect(await values("Requests over time")).toEqual([
      "48 requests (1 failed)",
      "1 request",
      "0 requests",
    ]);
  });

  it("explains how to start when there is no data", async () => {
    show(async () => ({ ...OVERVIEW, totals: { ...OVERVIEW.totals, requests: 0, traces: 0 } }));

    expect(await screen.findByText("No data in this range")).toBeVisible();
    expect(screen.getByRole("link", { name: "API keys" })).toBeVisible();
  });

  it("shows an error that can be retried", async () => {
    show(() => Promise.reject(new ApiError(422, "VALIDATION_ERROR", "Request validation failed.")));

    expect(await screen.findByRole("alert")).toHaveTextContent("Request validation failed.");
    expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
  });
});
