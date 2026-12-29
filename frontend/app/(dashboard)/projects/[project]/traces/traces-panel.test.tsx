import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectProvider } from "@/components/project-provider";
import { QueryProvider } from "@/components/query-provider";
import type { TraceSummary } from "@/lib/analytics";
import { api, ApiError } from "@/lib/api";
import { location, router } from "@/test/navigation";

import { TracesPanel } from "./traces-panel";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const trace = (name: string | null, change: Partial<TraceSummary> = {}): TraceSummary => ({
  trace_id: `id-of-${name}`,
  name,
  status: "success",
  agent_name: null,
  workflow_name: null,
  environment: null,
  start_time: "2026-12-15T11:00:00Z",
  duration_ms: 10,
  span_count: 1,
  llm_call_count: 0,
  error_count: 0,
  providers: [],
  tokens: { input: 0, output: 0, cached_input: 0, reasoning: 0, unknown_count: 0 },
  cost: { amount: "0", currency: "USD", unavailable_count: 0, estimated_count: 0, complete: true },
  ...change,
});
const page = (names: string[], cursor: string | null = null) => ({
  data: names.map((name) => trace(name)),
  next_cursor: cursor,
  has_more: cursor !== null,
});

function show(answer: (query: URLSearchParams) => unknown) {
  vi.mocked(api).mockImplementation(async (path) =>
    path.startsWith("/projects")
      ? { data: [{ id: "p1", name: "Alpha", slug: "alpha" }] }
      : answer(new URLSearchParams(path.split("?")[1])),
  );
  render(
    <QueryProvider>
      <ProjectProvider>
        <TracesPanel />
      </ProjectProvider>
    </QueryProvider>,
  );
}

const names = () => 
  screen.getAllByRole("row").slice(1).map((row) => row.firstElementChild?.textContent);
const loadMore = () => fireEvent.click(screen.getByRole("button", { name: "Load more" }));

describe("TracesPanel", () => {
  beforeEach(() => {
    vi.mocked(api).mockReset();
    location.pathname = "/projects/alpha/traces";
    location.params = { project: "alpha" };
  });

  it("adds the next page, with the same range, filters and sort", async () => {
    location.search = "status=error&sort=-cost&range=1h";
    const queries: URLSearchParams[] = [];
    show((query) => {
      queries.push(query);
      return query.has("cursor") ? page(["c"]) : page(["a", "b"], "next");
    });
    await screen.findByText("a");
    loadMore();
    await screen.findByText("c");

    expect(names()).toEqual(["a", "b", "c"]);
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    const [first, second] = queries.map((query) => Object.fromEntries(query));
    expect(first).toMatchObject({ project_id: "p1", status: "error", sort: "-cost" });
    expect(second).toEqual({ ...first, cursor: "next" });
  });

  it("keeps the pages when the next one fails, and tries it again", async () => {
    let fails = true;
    show((query) => {
      if (!query.has("cursor")) return page(["a"], "next");
      if (fails) throw new ApiError(422, "VALIDATION_ERROR", "Request validation failed.");
      return page(["b"]);
    });
    await screen.findByText("a");
    loadMore();
    expect(await screen.findByRole("alert")).toHaveTextContent("Request validation failed.");
    expect(names()).toEqual(["a"]);

    fails = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(names()).toEqual(["a", "b"]));
  });

  it("puts the sort in the address and keeps the filters", async () => {
    location.search = "agent=planner";
    show(() => page(["a"]));
    fireEvent.change(await screen.findByLabelText("Sort"), { target: { value: "-duration" } });

    expect(router.replace).toHaveBeenCalledWith(
      "/projects/alpha/traces?agent=planner&sort=-duration",
      { scroll: false },
    );
  });

  it("shows the ID of a trace whose root has not arrived", async () => {
    show(() => ({ ...page([]), data: [trace(null, { status: "incomplete" })] }));

    expect(await screen.findByText("id-of-null")).toBeVisible();
    expect(screen.getByText("incomplete")).toBeVisible();
  });

  it("says when there are no traces", async () => {
    show(() => page([]));

    expect(await screen.findByText("No traces in this range")).toBeVisible();
  });
});
