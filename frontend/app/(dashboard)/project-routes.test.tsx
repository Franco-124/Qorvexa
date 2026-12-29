import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MainNav } from "@/components/main-nav";
import { ProjectProvider } from "@/components/project-provider";
import { ProjectSelector } from "@/components/project-selector";
import { QueryProvider } from "@/components/query-provider";
import { api } from "@/lib/api";
import { location, router } from "@/test/navigation";

import HomePage from "./page";
import ProjectLayout from "./projects/[project]/layout";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

const project = (id: string) => ({ id, name: `Project ${id}`, slug: `slug-${id}` });

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(api).mockResolvedValue({ data: [project("a"), project("b")] });
});

function show(page: ReactNode) {
  return render(
    <QueryProvider>
      <ProjectProvider>
        <ProjectSelector />
        <MainNav />
        {page}
      </ProjectProvider>
    </QueryProvider>,
  );
}

function open(slug: string, path = "overview") {
  location.pathname = `/projects/${slug}/${path}`;
  location.params = { project: slug };
  return show(<ProjectLayout>content</ProjectLayout>);
}

describe("project addresses", () => {
  it("shows the project of the address, not the one selected before", async () => {
    window.localStorage.setItem("qorvexa.project", "a");
    open("slug-b");

    expect(await screen.findByText("content")).toBeVisible();
    expect(screen.getByLabelText("Project")).toHaveValue("b");
    expect(window.localStorage.getItem("qorvexa.project")).toBe("b");
    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute(
      "href",
      "/projects/slug-b/overview",
    );
  });

  it("says so when the project does not exist", async () => {
    open("deleted");

    expect(await screen.findByText("Project not found")).toBeVisible();
    expect(screen.queryByText("content")).toBeNull();
  });

  it("opens the same section of another project, without the open trace", async () => {
    open("slug-a", "traces/0af7651916cd43dd8448eb211c80319c");
    const selector = await screen.findByLabelText("Project");
    fireEvent.change(selector, { target: { value: "b" } });

    expect(router.push).toHaveBeenCalledWith("/projects/slug-b/traces");
  });

  it("does not leave the settings when another project is selected", async () => {
    location.pathname = "/settings/general";
    show(null);
    const selector = await screen.findByLabelText("Project");
    fireEvent.change(selector, { target: { value: "b" } });

    expect(selector).toHaveValue("b");
    expect(router.push).not.toHaveBeenCalled();
  });
});

describe("home", () => {
  it("opens the last project", async () => {
    window.localStorage.setItem("qorvexa.project", "b");
    show(<HomePage />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/projects/slug-b/overview"));
    expect(router.replace).toHaveBeenCalledTimes(1);
  });

  it("opens the settings when there is no project", async () => {
    vi.mocked(api).mockResolvedValue({ data: [] });
    show(<HomePage />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/settings/projects"));
  });
});
