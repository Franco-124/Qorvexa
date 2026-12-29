import { describe, expect, it } from "vitest";

import { span } from "@/test/spans";

import { toTimeline, toTreeRows } from "./trace-tree";

const lines = (...args: Parameters<typeof toTreeRows>) =>
  toTreeRows(...args).map(({ span: { span_id: id }, depth }) => "-".repeat(depth) + id);

describe("toTreeRows", () => {
  it("builds the tree from spans in any order", () => {
    const spans = [
      span("tool", "agent", 3),
      span("second", "root", 5),
      span("agent", "root", 1),
      span("llm", "agent", 2),
      span("root", null, 0),
    ];

    const tree = ["root", "-agent", "--llm", "--tool", "-second"];
    expect(lines(spans, "root")).toEqual(tree);
    expect(lines(spans.toReversed(), "root")).toEqual(tree);
  });

  it("puts a span without its parent under the root", () => {
    const spans = [span("lost", "missing", 1, { orphan: true }), span("root", null)];

    expect(lines(spans, "root")).toEqual(["root", "-lost"]);
  });

  it("puts the spans at the top while the root has not arrived", () => {
    const spans = [span("b", "missing", 2), span("a", "missing", 1), span("child", "b", 3)];

    expect(lines(spans, null)).toEqual(["a", "b", "-child"]);
  });

  it("shows spans that are parents of each other, once", () => {
    const spans = [span("root", null), span("a", "b", 1), span("b", "a", 2), span("self", "self", 3)];

    expect(lines(spans, "root")).toEqual(["root", "a", "-b", "self"]);
  });

  it("orders siblings by microseconds", () => {
    const at = (id: string, time: string) => span(id, "root", 0, { start_time: time });
    const late = at("late", "2026-12-15T12:00:00.000200Z");
    const early = at("early", "2026-12-15T12:00:00.000100Z");

    expect(lines([late, early, span("root", null)], "root")).toEqual(["root", "-early", "-late"]);
  });

  it("does not run out of stack in a deep trace", () => {
    const chain = Array.from({ length: 20_000 }, (_, n) => span(`s${n}`, n ? `s${n - 1}` : null));

    expect(toTreeRows(chain, "s0").at(-1)?.depth).toBe(19_999);
  });
});

describe("toTimeline", () => {
  it("places every span in the time that all of them take", () => {
    const root = span("root", null, 0, { duration_ms: 4000 });
    const late = span("late", "root", 3, { duration_ms: 5000 });
    const place = toTimeline([late, root]);

    expect(place(root)).toEqual({ left: 0, width: 50 });
    expect(place(late)).toEqual({ left: 37.5, width: 62.5 });
  });

  it("fills the line when nothing took time", () => {
    const only = span("only", null, 0, { duration_ms: 0 });

    expect(toTimeline([only])(only)).toEqual({ left: 0, width: 100 });
  });
});
