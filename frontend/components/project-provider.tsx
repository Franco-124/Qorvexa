"use client";

import { createContext, useContext, useState, type ReactNode } from "react";

import { useProjectList, type Project } from "@/lib/projects";

const STORAGE_KEY = "qorvexa.project";

type ProjectState = {
  /** The project every page shows. `null` while loading, on error, or when there is none. */
  project: Project | null;
  projects: Project[];
  isPending: boolean;
  error: Error | null;
  retry: () => void;
  select: (id: string) => void;
};

const ProjectContext = createContext<ProjectState | null>(null);

/** Keeps the selected project between visits. Falls back to the first one. */
export function ProjectProvider({ children }: { children: ReactNode }) {
  const { data, isPending, error, refetch } = useProjectList();
  const [selected, setSelected] = useState<string | null>(null);

  const projects = data ?? [];
  // Read once the list is here, which never happens on the server.
  const id = selected ?? (data ? readStored() : null);
  const project = projects.find((candidate) => candidate.id === id) ?? projects[0] ?? null;

  function select(next: string) {
    setSelected(next);
    store(next);
  }

  return (
    <ProjectContext
      value={{ project, projects, isPending, error, retry: () => void refetch(), select }}
    >
      {children}
    </ProjectContext>
  );
}

export function useProject(): ProjectState {
  const state = useContext(ProjectContext);
  if (!state) throw new Error("useProject needs a ProjectProvider above it.");
  return state;
}

// Storage can be blocked by the browser. The selection then lasts until the page is closed.
function readStored(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function store(id: string): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, id);
  } catch {
    return;
  }
}
