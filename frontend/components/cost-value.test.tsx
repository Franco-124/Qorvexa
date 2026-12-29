import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CostValue } from "./cost-value";

const COST = { amount: "1.5", currency: "USD", unavailable_count: 0, estimated_count: 0, complete: true };

describe("CostValue", () => {
  it.each([
    ["a known cost", {}, "$1.50", null],
    ["an estimated part", { estimated_count: 1 }, "≈ $1.50", "1 call with an estimated cost"],
    ["a missing part", { unavailable_count: 2, complete: false }, "≥ $1.50", "2 calls without a known cost"],
    ["no known cost", { amount: null, unavailable_count: 1, complete: false }, "unavailable", null],
  ])("tells %s", (_, change, text, title) => {
    const { container } = render(<CostValue cost={{ ...COST, ...change }} />);

    expect(container).toHaveTextContent(text);
    expect(container.firstElementChild?.getAttribute("title")).toBe(title);
  });
});
