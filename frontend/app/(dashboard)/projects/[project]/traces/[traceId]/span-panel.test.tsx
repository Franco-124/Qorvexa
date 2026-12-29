import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { span } from "@/test/spans";

import { SpanPanel } from "./span-panel";

const COST = { currency: "USD", reason: null, pricing_record_id: null };
const USAGE = {
  input_tokens: 1000,
  output_tokens: null,
  cached_input_tokens: 0,
  cache_write_input_tokens: null,
  reasoning_tokens: null,
};
const value = (label: string) => screen.getByText(label).nextElementSibling?.textContent;

describe("SpanPanel", () => {
  it.each([
    [{ amount: "0.0011400000", source: "calculated" }, "$0.00114 (calculated)"],
    [{ amount: "0.5000000000", source: "provider_reported" }, "$0.50 (provider reported)"],
    [
      { amount: "0.1000000000", source: "estimated", reason: "missing_price_dimension" },
      "$0.10 (estimated: a price of this model is missing)",
    ],
    [
      { amount: null, source: "unavailable", reason: "unknown_model" },
      "unavailable (no price for this model)",
    ],
  ])("says where the cost %o comes from", (cost, text) => {
    render(<SpanPanel span={span("a", null, 0, { cost: { ...COST, ...cost } })} events={[]} />);

    expect(value("Cost")).toBe(text);
  });

  it("tells zero tokens from tokens that were not reported", () => {
    render(<SpanPanel span={span("a", null, 0, { usage: USAGE })} events={[]} />);

    expect(value("Input tokens")).toBe("1,000");
    expect(value("Cached input")).toBe("0");
    expect(value("Output tokens")).toBe("not reported");
  });

  it("shows the error and the events", () => {
    const failed = span("a", null, 0, {
      status: "error",
      error: { type: "RateLimitError", message: "Slow down" },
    });
    const event = {
      event_id: "e1",
      span_id: "a",
      name: "retry",
      timestamp: "2026-12-15T12:00:00.250000Z",
      attributes: { attempt: 2 },
    };
    render(<SpanPanel span={failed} events={[event]} />);

    expect(screen.getByText("RateLimitError")).toBeVisible();
    expect(screen.getByText("Slow down")).toBeVisible();
    expect(screen.getByText("retry")).toHaveTextContent("250 ms after the start");
    expect(screen.getByText(/"attempt": 2/)).toBeVisible();
  });

  it("shows no cost, usage or content for a span that has none", () => {
    render(<SpanPanel span={span("a", null)} events={[]} />);

    for (const label of ["Cost", "Input tokens", "Content", "Metadata", "Events"]) {
      expect(screen.queryByText(label)).toBeNull();
    }
  });

  it("shows captured content as text, never as HTML", () => {
    const content = { input: "<img src=x>" };
    render(<SpanPanel span={span("a", null, 0, { content })} events={[]} />);

    expect(screen.getByText(/<img src=x>/)).toBeVisible();
    expect(document.querySelector("img")).toBeNull();
  });
});
