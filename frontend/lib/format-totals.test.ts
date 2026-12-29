import { describe, expect, it } from "vitest";

import { formatCount, formatDuration, formatMoney, formatPercent } from "./format";

describe("formats of the totals", () => {
  it.each([
    [null, "—"],
    ["0.0000000000", "$0.00"],
    ["0.0000026100", "$0.00000261"],
    ["0.2610000000", "$0.261"],
    ["0.5000000000", "$0.50"],
    ["1234.5678000000", "$1,234.57"],
    ["0.0028650000", "$0.00287"],
    ["0.9999000000", "$1.00"],
    ["1.0050000000", "$1.01"],
  ])("shows the amount %s as %s", (amount, text) => {
    expect(formatMoney(amount)).toBe(text);
  });

  it.each([
    [null, "—"],
    [0, "0"],
    [9999, "9,999"],
    [1_250_000, "1.3M"],
  ])("shows the count %s as %s", (count, text) => {
    expect(formatCount(count)).toBe(text);
  });

  it.each([
    [null, "—"],
    [0, "0 ms"],
    [0.1234, "0.123 ms"],
    [999.7, "1 s"],
    [3020.5, "3.02 s"],
    [59_990, "1m 0s"],
    [125_000, "2m 5s"],
    [7_260_000, "2h 1m"],
  ])("shows the duration %s as %s", (duration, text) => {
    expect(formatDuration(duration)).toBe(text);
  });

  it("does not show an unknown rate as zero", () => {
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(0.0208)).toBe("2.1%");
  });
});
