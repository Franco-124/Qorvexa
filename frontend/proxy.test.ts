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

  it("never forwards to a host taken from the request path", () => {
    vi.stubEnv("QORVEXA_BACKEND_URL", "http://backend:8000");

    expect(rewriteOf("//evil.example/api/x")).toBeNull();
    expect(new URL(rewriteOf("/api//evil.example/x") ?? "").host).toBe("backend:8000");
  });

  it("sends pages without a session to the login, and remembers them", () => {
    const response = proxy(new NextRequest("http://dashboard.example/traces?status=error"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe(
      "http://dashboard.example/login?next=%2Ftraces%3Fstatus%3Derror",
    );
  });

  it.each([
    ["the login", "/login", undefined],
    ["a page with a session", "/traces", "qorvexa_session=token"],
  ])("lets %s through", (_, path, cookie) => {
    const headers = cookie ? { cookie } : undefined;
    const response = proxy(new NextRequest(`http://dashboard.example${path}`, { headers }));

    expect(response.headers.get("x-middleware-next")).toBe("1");
  });

  it("gives each page a policy that only runs its own scripts", () => {
    const policies = ["/login", "/login"].map((path) => {
      const response = proxy(new NextRequest(`http://dashboard.example${path}`));
      const policy = response.headers.get("content-security-policy") ?? "";
      // Next.js takes the nonce of its scripts from the header of the request.
      expect(response.headers.get("x-middleware-request-content-security-policy")).toBe(policy);
      return policy;
    });

    expect(policies[0]).toMatch(/script-src 'self' 'nonce-[\w-]{36}' 'strict-dynamic';/);
    expect(policies[0]).toContain("frame-ancestors 'none'");
    expect(policies[0]).not.toEqual(policies[1]);
  });
});
