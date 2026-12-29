import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "./api";

const fetchMock = vi.fn<typeof fetch>();
const assign = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.spyOn(window, "location", "get").mockReturnValue({
    pathname: "/traces",
    search: "?status=error",
    assign,
  } as unknown as Location);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  fetchMock.mockReset();
  assign.mockReset();
});

const errorBody = (code: string) =>
  JSON.stringify({
    error: { code, message: "Safe message.", details: [{ field: "name", issue: "too long" }] },
    request_id: "req-1",
  });

describe("api", () => {
  it("returns the JSON body, and nothing for 204", async () => {
    fetchMock.mockResolvedValueOnce(Response.json({ data: [1] }));
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));

    expect(await api("/projects")).toEqual({ data: [1] });
    expect(await api("/auth/logout", { method: "POST" })).toBeUndefined();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/projects");
  });

  it("sends the CSRF header on every change and never on reads", async () => {
    fetchMock.mockImplementation(async () => new Response(null, { status: 204 }));

    await api("/projects");
    await api("/projects/1", { method: "DELETE" });

    const csrf = fetchMock.mock.calls.map(([, init]) =>
      new Headers(init?.headers).get("X-Qorvexa-CSRF"),
    );
    expect(csrf).toEqual([null, "1"]);
  });

  it("throws the error of the contract", async () => {
    fetchMock.mockResolvedValueOnce(new Response(errorBody("conflict"), { status: 409 }));

    await expect(api("/projects", { method: "POST", body: {} })).rejects.toMatchObject({
      status: 409,
      code: "conflict",
      message: "Safe message.",
      details: [{ field: "name", issue: "too long" }],
      requestId: "req-1",
    });
    expect(assign).not.toHaveBeenCalled();
  });

  it("goes to the login and back when the session has expired", async () => {
    fetchMock.mockResolvedValueOnce(new Response(errorBody("unauthenticated"), { status: 401 }));

    await expect(api("/projects")).rejects.toBeInstanceOf(ApiError);
    expect(assign).toHaveBeenCalledWith("/login?next=%2Ftraces%3Fstatus%3Derror");
  });

  it.each([
    ["an HTML error page", new Response("<html>", { status: 502 }), 502],
    ["an HTML success page", new Response("<html>"), 200],
  ])("does not trust %s", async (_, response, status) => {
    fetchMock.mockResolvedValueOnce(response);

    await expect(api("/projects")).rejects.toMatchObject({ name: "ApiError", status });
  });

  it("reports a server that cannot be reached", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));

    await expect(api("/projects")).rejects.toMatchObject({ status: 0, code: "network_error" });
  });
});
