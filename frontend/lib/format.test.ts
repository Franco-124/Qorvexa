import { expect, it } from "vitest";

import { formatPrice } from "./format";

it.each([
  ["0.400000000", "$0.40"],
  ["15.000000000", "$15.00"],
  ["0.012500000", "$0.0125"],
  ["0.000000001", "$0.000000001"],
  ["100", "$100.00"],
  ["0.000000000", "$0.00"],
])("shows the price %s as %s", (amount, expected) => {
  expect(formatPrice(amount)).toBe(expected);
});
