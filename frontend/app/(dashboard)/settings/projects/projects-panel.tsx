"use client";

import type { FormEvent } from "react";

import { useProject } from "@/components/project-provider";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";
import { errorMessage, fieldErrors } from "@/lib/api";
import { useCreateProject } from "@/lib/projects";

export function ProjectsPanel() {
  return (
    <div className="max-w-2xl space-y-6">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold">Projects</h1>
        <p className="text-sm text-muted-foreground">
          Each project has its own API keys, traces and settings.
        </p>
      </div>
      <ProjectTable />
      <CreateProjectForm />
    </div>
  );
}

function ProjectTable() {
  const { project: current, projects, isPending, error, retry, select } = useProject();
  if (isPending) return <LoadingNotice />;
  if (error) return <ErrorNotice error={error} onRetry={retry} />;
  if (projects.length === 0) {
    return <EmptyNotice title="No projects yet">Create the first one to receive traces.</EmptyNotice>;
  }
  return (
    <ul className="divide-y rounded-lg border bg-card">
      {projects.map((project) => (
        <li key={project.id} className="flex items-center gap-3 p-3 text-sm">
          <div className="min-w-0 flex-1">
            <p className="truncate font-medium">{project.name}</p>
            <p className="truncate font-mono text-xs text-muted-foreground">{project.slug}</p>
          </div>
          {project.id === current?.id ? (
            <span className="px-3 text-xs text-muted-foreground">Selected</span>
          ) : (
            <Button
              variant="outline"
              size="sm"
              aria-label={`Select ${project.name}`}
              onClick={() => select(project)}
            >
              Select
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}

function CreateProjectForm() {
  const { select } = useProject();
  const create = useCreateProject();
  const fields = fieldErrors(create.error);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    create.mutate(
      { name: String(new FormData(form).get("name")) },
      {
        onSuccess: (project) => {
          form.reset();
          select(project);
        },
      },
    );
  }

  return (
    <form onSubmit={submit} className="max-w-md space-y-4">
      <h2 className="font-semibold">New project</h2>
      {/* The slug comes from the name, so its errors belong here too. */}
      <Field label="Name" name="name" required maxLength={120} error={fields.name ?? fields.slug} />
      {create.error && (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(create.error)}
        </p>
      )}
      <Button type="submit" disabled={create.isPending}>
        {create.isPending ? "Creating…" : "Create project"}
      </Button>
    </form>
  );
}
