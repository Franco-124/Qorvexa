import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectProvider } from "@/components/project-provider";
import { QueryProvider } from "@/components/query-provider";
import { api } from "@/lib/api";
import { location, router } from "@/test/navigation";

import { FilterBar } from "./filter-bar";

vi.mock("@/lib/api", async (original) => ({ ...(await original<object>()), api: vi.fn() }));

beforeEach(() => {
  vi.mocked(api).mockImplementation(async (path) => ({
    data: path.startsWith("/projects")
      ? [{ id: "p1", name: "Alpha", slug: "alpha" }]
      : [{ provider: "openai", model: "b" }, { provider: "own", model: "a" }],
  }));
  location.pathname = "/projects/alpha/overview";
  location.params = { project: "alpha" };
});

function show(search = "") {
  location.search = search;
  render(
    <QueryProvider>
      <ProjectProvider>
        <FilterBar />
      </ProjectProvider>
    </QueryProvider>,
  );
}

const choose = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const apply = () => fireEvent.click(screen.getByRole("button", { name: "Filter" }));
const opened = (query: string) =>
  expect(router.replace).toHaveBeenLastCalledWith(`/projects/alpha/overview?${query}`, {
    scroll: false,
  });

describe("FilterBar", () => {
  it("puts the range and the filters in the address", () => {
    show("agent=planner");
    choose("Time range", "7d");
    opened("agent=planner&range=7d");

    choose("Value", " gpt ");
    apply();
    opened("agent=planner&model=gpt");

    choose("Filter by", "status");
    choose("Value", "error");
    opened("agent=planner&status=error");
  });

  it("removes one filter", () => {
    show("range=7d&agent=planner&metadata.tier=gold");
    fireEvent.click(screen.getByRole("button", { name: "Remove filter tier: gold" }));

    opened("range=7d&agent=planner");
  });

  it("needs a key and a value to filter by metadata", () => {
    show();
    choose("Filter by", "metadata");
    choose("Value", "gold");
    apply();
    expect(screen.getByLabelText("Value")).toBeInvalid();
    expect(router.replace).not.toHaveBeenCalled();

    choose("Value", "tier=gold");
    apply();
    opened("metadata.tier=gold");
  });

  it("suggests the values that the project has", async () => {
    show();
    const values = () =>
      [...document.querySelectorAll("datalist option")].map((option) => option.getAttribute("value"));

    await waitFor(() => expect(values()).toEqual(["a", "b"]));
  });
});
