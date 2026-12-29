"use client";

import { useProject } from "@/components/project-provider";
import { Select } from "@/components/ui/select";

export function ProjectSelector() {
  const { project, projects, select } = useProject();
  if (!project) return null;
  return (
    <Select
      aria-label="Project"
      className="max-md:w-auto max-md:min-w-0 max-md:flex-1"
      value={project.id}
      onChange={(event) => {
        const next = projects.find(({ id }) => id === event.target.value);
        if (next) select(next);
      }}
    >
      {projects.map(({ id, name }) => (
        <option key={id} value={id}>
          {name}
        </option>
      ))}
    </Select>
  );
}
