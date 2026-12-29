import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectProvider } from "@/components/project-provider";
import { ProjectSelector } from "@/components/project-selector";
import { QueryProvider } from "@/components/query-provider";
import { api, ApiError } from "@/lib/api";

import { ProjectsPanel } from "./projects-panel";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const project = (id: string) => ({ id, name: `Project ${id}`, slug: id });

beforeEach(() => {
  vi.mocked(api).mockReset();
  window.localStorage.clear();
});

function show() {
  render(
    <QueryProvider>
      <ProjectProvider>
        <ProjectSelector />
        <ProjectsPanel />
      </ProjectProvider>
    </QueryProvider>,
  );
}

const create = (name: string) => {
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: name } });
  fireEvent.click(screen.getByRole("button", { name: "Create project" }));
};

describe("projects", () => {
  it("creates the first project and selects it", async () => {
    vi.mocked(api).mockResolvedValueOnce({ data: [] });
    show();
    expect(await screen.findByText("No projects yet")).toBeVisible();
    expect(screen.queryByLabelText("Project")).toBeNull();

    vi.mocked(api).mockResolvedValueOnce(project("b"));
    vi.mocked(api).mockResolvedValueOnce({ data: [project("a"), project("b")] });
    create("Project b");

    await waitFor(() => expect(screen.getByLabelText("Project")).toHaveValue("b"));
    expect(api).toHaveBeenCalledWith("/projects", { method: "POST", body: { name: "Project b" } });
    expect(screen.getByLabelText("Name")).toHaveValue("");
  });

  it("remembers the selected project, and forgets one that no longer exists", async () => {
    vi.mocked(api).mockResolvedValue({ data: [project("a"), project("b")] });
    window.localStorage.setItem("qorvexa.project", "deleted");
    show();
    expect(await screen.findByLabelText("Project")).toHaveValue("a");

    fireEvent.click(screen.getByRole("button", { name: "Select Project b" }));

    expect(screen.getByLabelText("Project")).toHaveValue("b");
    expect(window.localStorage.getItem("qorvexa.project")).toBe("b");
  });

  it("shows a slug conflict next to the name", async () => {
    vi.mocked(api).mockResolvedValueOnce({ data: [project("a")] });
    show();
    await screen.findByLabelText("Project");
    const details = [{ field: "slug", issue: "is already in use" }];
    vi.mocked(api).mockRejectedValueOnce(new ApiError(409, "conflict", "Slug in use.", details));
    create("Project a");

    expect(await screen.findByRole("alert")).toHaveTextContent("Slug in use.");
    expect(screen.getByLabelText("Name")).toHaveAccessibleDescription("is already in use");
  });

  it("offers another try when the list cannot be loaded", async () => {
    vi.mocked(api).mockRejectedValueOnce(new ApiError(403, "forbidden", "Not allowed."));
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent("Not allowed.");

    vi.mocked(api).mockResolvedValueOnce({ data: [project("a")] });
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByLabelText("Project")).toHaveValue("a");
  });
});
