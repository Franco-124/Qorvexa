import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectProvider } from "@/components/project-provider";
import { QueryProvider } from "@/components/query-provider";
import { api, ApiError } from "@/lib/api";

import { ApiKeysPanel } from "./api-keys-panel";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const SECRET = "qvx_a1B2c3D4_not-a-real-secret";
const KEY = {
  id: "k1",
  name: "production-api",
  prefix: "a1B2c3D4",
  created_at: "2026-12-15T12:01:00.000000Z",
  last_used_at: null,
  revoked_at: null,
};

/** A small backend: one project and its keys. */
function backend(keys: object[], onCreate?: () => never) {
  vi.mocked(api).mockImplementation(async (path, { method = "GET" } = {}) => {
    if (path === "/projects") return { data: [{ id: "p1", name: "Support agent" }] };
    if (method === "POST") {
      onCreate?.();
      keys.push(KEY);
      return { ...KEY, secret: SECRET };
    }
    if (method === "DELETE") keys[0] = { ...KEY, revoked_at: "2026-12-16T00:00:00.000000Z" };
    return { data: [...keys] };
  });
}

beforeEach(() => void vi.mocked(api).mockReset());

function show() {
  render(
    <QueryProvider>
      <ProjectProvider>
        <ApiKeysPanel />
      </ProjectProvider>
    </QueryProvider>,
  );
}

async function create() {
  fireEvent.change(await screen.findByLabelText("Name"), { target: { value: "production-api" } });
  fireEvent.click(screen.getByRole("button", { name: "Create key" }));
}

describe("API keys", () => {
  it("shows a new key once", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    backend([]);
    show();
    expect(await screen.findByText("No API keys yet")).toBeVisible();
    await create();

    expect(await screen.findByText(SECRET)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Copy production-api" }));
    expect(await screen.findByText("Copied")).toBeVisible();
    expect(writeText).toHaveBeenCalledWith(SECRET);
    vi.unstubAllGlobals();

    fireEvent.click(screen.getByRole("button", { name: "I have saved it" }));
    await waitFor(() => expect(screen.queryByText(SECRET)).toBeNull());
    expect(await screen.findByText("qvx_a1B2c3D4_…")).toBeVisible();
    expect(screen.getByText(/Never used/)).toBeVisible();
  });

  it("revokes a key only after a confirmation", async () => {
    backend([KEY]);
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Revoke production-api" }));
    expect(api).not.toHaveBeenCalledWith("/projects/p1/keys/k1", { method: "DELETE" });

    fireEvent.click(screen.getByRole("button", { name: "Yes, revoke" }));

    expect(await screen.findByText(/^Revoked/)).toBeVisible();
    expect(api).toHaveBeenCalledWith("/projects/p1/keys/k1", { method: "DELETE" });
    await waitFor(() => expect(screen.queryByRole("button", { name: /Revoke/ })).toBeNull());
  });

  it("explains why a key could not be created", async () => {
    backend([], () => {
      throw new ApiError(503, "unavailable", "Try again later.");
    });
    show();
    await create();

    expect(await screen.findByRole("alert")).toHaveTextContent("Try again later.");
    expect(screen.getByRole("button", { name: "Create key" })).toBeEnabled();
  });
});
