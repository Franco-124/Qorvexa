import { describe, expect, it } from "vitest";

import { loginPath, safeNextPath } from "./login-path";

describe("login paths", () => {
  it("remembers the requested page", () => {
    expect(loginPath("/traces?status=error&x=1")).toBe(
      "/login?next=%2Ftraces%3Fstatus%3Derror%26x%3D1",
    );
    expect(loginPath("/")).toBe("/login");
  });

  it("returns to a page of this site", () => {
    expect(safeNextPath("/traces?status=error#top")).toBe("/traces?status=error#top");
  });

  it.each([
    undefined,
    "",
    "traces",
    "https://evil.example",
    "javascript:alert(1)",
    "//evil.example",
    "/\\evil.example",
    "/\t/evil.example",
    "/x/..//evil.example",
  ])("ignores %j", (next) => {
    expect(safeNextPath(next)).toBe("/");
  });
});
