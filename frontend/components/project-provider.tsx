"use client";

import { useParams, usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { projectPath, sectionOf } from "@/lib/project-path";
import { useProjectList, type Project } from "@/lib/projects";

const STORAGE_KEY = "qorvexa.project";

type ProjectState = {
  /**
   * The project of the address or, in the pages without one, the last that was selected. `null`
   * while loading, on error, and when there is none.
   */
  project: Project | null;
  projects: Project[];
  isPending: boolean;
  error: Error | null;
  retry: () => void;
  select: (project: Project) => void;
};

const ProjectContext = createContext<ProjectState | null>(null);

export function ProjectProvider({ children }: { children: ReactNode }) {
  const { data, isPending, error, refetch } = useProjectList();
  const [selected, setSelected] = useState<string | null>(null);
  const { project: slug } = useParams<{ project?: string }>();
  const section = sectionOf(usePathname());
  const router = useRouter();

  const projects = data ?? [];
  // Storage is read once the list is here, which never happens on the server.
  const id = selected ?? (data ? readStored() : null);
  const project = slug
    ? (projects.find((candidate) => candidate.slug === slug) ?? null)
    : (projects.find((candidate) => candidate.id === id) ?? projects[0] ?? null);

  // Settings keeps showing the project of the page that the user comes from.
  const opened = slug && project ? project.id : null;
  if (opened && opened !== selected) setSelected(opened);
  useEffect(() => {
    if (opened) store(opened);
  }, [opened]);

  function select(next: Project) {
    setSelected(next.id);
    store(next.id);
    if (section) router.push(projectPath(next.slug, section));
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
