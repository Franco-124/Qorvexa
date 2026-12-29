import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectProvider } from "@/components/project-provider";
import { QueryProvider } from "@/components/query-provider";
import { api, ApiError } from "@/lib/api";
import type { Project } from "@/lib/projects";

import { GeneralPanel } from "./general-panel";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const project = (id: string): Project => ({
  id,
  name: `Project ${id}`,
  slug: id,
  content_capture_enabled: false,
  retention_days: null,
  effective_retention_days: 30,
  created_at: "2026-12-15T12:00:00.000000Z",
  updated_at: "2026-12-15T12:00:00.000000Z",
});

/** A small backend that applies changes and deletions. */
function backend(onPatch?: () => never) {
  let projects = [project("a"), project("b")];
  vi.mocked(api).mockImplementation(async (path, { method = "GET", body } = {}) => {
    const id = path.split("/")[2];
    if (method === "PATCH") {
      onPatch?.();
      projects = projects.map((item) => (item.id === id ? { ...item, ...(body as object) } : item));
    }
    if (method === "DELETE") projects = projects.filter((item) => item.id !== id);
    return { data: projects };
  });
}

const type = (label: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const save = () => fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
const patched = (body: object) =>
  expect(api).toHaveBeenCalledWith("/projects/a", { method: "PATCH", body });

beforeEach(() => {
  vi.mocked(api).mockReset();
  window.localStorage.clear();
});

async function show() {
  render(
    <QueryProvider>
      <ProjectProvider>
        <GeneralPanel />
      </ProjectProvider>
    </QueryProvider>,
  );
  await screen.findByRole("heading", { name: "Settings of Project a" });
}

describe("project settings", () => {
  it("sends only the changed fields, and an empty retention as the default", async () => {
    backend();
    await show();
    expect(screen.getByLabelText(/Keep traces/)).toHaveAccessibleDescription(/default \(30 days\)/);

    fireEvent.click(screen.getByLabelText("Store prompts and completions"));
    type(/Keep traces/, "0");
    save();
    expect(await screen.findByRole("status")).toHaveTextContent("Settings saved.");
    patched({ content_capture_enabled: true, retention_days: 0 });

    await waitFor(() => {
      type(/Keep traces/, "");
      save();
      patched({ retention_days: null });
    });
  });

  it("shows why the settings were refused", async () => {
    backend(() => {
      const details = [{ field: "retention_days", issue: "is too large" }];
      throw new ApiError(422, "validation_error", "Request validation failed.", details);
    });
    await show();
    type(/Keep traces/, "3650");
    save();

    expect(await screen.findByRole("alert")).toHaveTextContent("Request validation failed.");
    expect(screen.getByLabelText(/Keep traces/)).toHaveAccessibleDescription("is too large");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("deletes the project only after its name is typed, and shows the next one", async () => {
    backend();
    await show();
    const button = screen.getByRole("button", { name: "Delete project" });
    type(/to confirm/, "Project");
    expect(button).toBeDisabled();

    type(/to confirm/, "Project a");
    fireEvent.click(button);

    expect(await screen.findByRole("heading", { name: "Settings of Project b" })).toBeVisible();
    expect(api).toHaveBeenCalledWith("/projects/a", { method: "DELETE" });
    expect(screen.getByLabelText(/to confirm/)).toHaveValue("");
  });
});
