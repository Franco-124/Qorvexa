import { expect, it } from "vitest";

import { ApiError } from "@/lib/api";

import { shouldRetry } from "./query-provider";

it("retries only failures that can recover by themselves", () => {
  const error = (status: number) => new ApiError(status, "x", "x");
  expect([0, 503, 404, 401].map((status) => shouldRetry(0, error(status)))).toEqual([
    true,
    true,
    false,
    false,
  ]);
  expect(shouldRetry(2, error(503))).toBe(false);
});
