import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectProvider } from "@/components/project-provider";
import { QueryProvider } from "@/components/query-provider";
import { api, ApiError } from "@/lib/api";
import type { TraceDetail } from "@/lib/trace-detail";
import { location, router } from "@/test/navigation";
import { span } from "@/test/spans";

import { TracePanel } from "./trace-panel";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const TRACE: TraceDetail = {
  trace_id: "4bf92f3577b34da6a3ce929d0e0e4736",
  name: "support",
  status: "success",
  agent_name: "planner",
  workflow_name: null,
  environment: null,
  start_time: "2026-12-15T12:00:00.000000Z",
  duration_ms: 4000,
  span_count: 3,
  llm_call_count: 0,
  error_count: 0,
  providers: [],
  tokens: { input: 0, output: 0, cached_input: 0, reasoning: 0, unknown_count: 0 },
  cost: { amount: "0", currency: "USD", unavailable_count: 0, estimated_count: 0, complete: true },
  root_span_id: "root",
  metadata: {},
};
const SPANS = [
  span("lost", "missing", 2, { orphan: true }),
  span("child", "root", 1),
  span("root", null),
];

function show(trace: TraceDetail | ApiError, spans = SPANS) {
  vi.mocked(api).mockImplementation(async (path) => {
    if (path.startsWith("/projects")) return { data: [{ id: "p1", name: "Alpha", slug: "alpha" }] };
    if (trace instanceof ApiError) throw trace;
    return path.includes("/spans?") ? { data: spans, events: [] } : trace;
  });
  render(
    <QueryProvider>
      <ProjectProvider>
        <TracePanel traceId={TRACE.trace_id} />
      </ProjectProvider>
    </QueryProvider>,
  );
}

const selected = async () =>
  within(await screen.findByRole("region", { name: "Selected span" })).getByRole("heading", {
    level: 2,
  }).textContent;

describe("TracePanel", () => {
  beforeEach(() => {
    location.pathname = `/projects/alpha/traces/${TRACE.trace_id}`;
    location.params = { project: "alpha" };
  });

  it("shows the tree and opens the root", async () => {
    show(TRACE);
    expect(await selected()).toBe("root");

    const rows = within(screen.getByRole("region", { name: "Spans" })).getAllByRole("button");
    expect(rows.map((row) => row.textContent)).toEqual([
      expect.stringContaining("Level 1:root"),
      expect.stringContaining("Level 2:child"),
      expect.stringMatching(/Level 2:lost.*orphan/),
    ]);
  });

  it("opens the span of the address", async () => {
    location.search = "span=child";
    show(TRACE);

    expect(await selected()).toBe("child");
    expect(screen.getByRole("button", { pressed: true })).toHaveTextContent("child");
  });

  it("puts the chosen span in the address", async () => {
    show(TRACE);
    fireEvent.click(await screen.findByRole("button", { name: /child/ }));

    expect(router.replace).toHaveBeenCalledWith(`${location.pathname}?span=child`, {
      scroll: false,
    });
  });

  it("shows a trace whose root has not arrived", async () => {
    show({ ...TRACE, name: null, status: "incomplete", root_span_id: null }, SPANS.slice(0, 1));

    expect(await screen.findByText(/root span has not arrived/)).toBeVisible();
    expect(await selected()).toBe("lost");
  });

  it("says when the trace does not exist", async () => {
    show(new ApiError(404, "NOT_FOUND", "Trace not found."));

    expect(await screen.findByText("Trace not found")).toBeVisible();
    expect(screen.getByRole("link", { name: "See all traces" })).toHaveAttribute(
      "href",
      "/projects/alpha/traces",
    );
  });
});
