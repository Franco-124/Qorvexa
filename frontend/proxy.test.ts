// @vitest-environment node
import { NextRequest } from "next/server";
import { describe, expect, it, vi } from "vitest";

import { proxy } from "./proxy";

function rewriteOf(path: string): string | null {
  const response = proxy(new NextRequest(`http://dashboard.example${path}`));
  return response.headers.get("x-middleware-rewrite");
}

describe("proxy", () => {
  it("forwards the path and the query to the backend of the environment", () => {
    vi.stubEnv("QORVEXA_BACKEND_URL", "http://backend:8000");

    expect(rewriteOf("/api/v1/pricing?provider=openai&at=2026-01-01T00%3A00%3A00Z")).toBe(
      "http://backend:8000/api/v1/pricing?provider=openai&at=2026-01-01T00%3A00%3A00Z",
    );
  });

  it.each([undefined, ""])("uses the local backend when the variable is %j", (value) => {
    vi.stubEnv("QORVEXA_BACKEND_URL", value);

    expect(rewriteOf("/api/v1/health")).toBe("http://localhost:8000/api/v1/health");
  });

  it("never lets the request path choose another host", () => {
    vi.stubEnv("QORVEXA_BACKEND_URL", "http://backend:8000");

    expect(new URL(rewriteOf("/api//evil.example/x") ?? "").host).toBe("backend:8000");
  });
});
