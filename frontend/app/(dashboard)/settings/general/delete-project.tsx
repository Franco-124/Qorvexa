"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { errorMessage } from "@/lib/api";
import { useDeleteProject, type Project } from "@/lib/projects";

/** Deleting cannot be undone, so the admin has to type the name of the project. */
export function DeleteProject({ project }: { project: Project }) {
  const remove = useDeleteProject(project.id);
  const [typed, setTyped] = useState("");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (typed === project.name) remove.mutate();
  }

  return (
    <form onSubmit={submit} className="space-y-4 rounded-lg border border-destructive/50 p-4">
      <div className="space-y-1">
        <h2 className="font-semibold">Delete this project</h2>
        <p className="text-sm text-muted-foreground">
          Its API keys stop working at once, and its traces are deleted. This cannot be undone.
        </p>
      </div>
      <Field
        label={`Type "${project.name}" to confirm`}
        name="confirmation"
        autoComplete="off"
        value={typed}
        onChange={(event) => setTyped(event.target.value)}
      />
      {remove.error && (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(remove.error)}
        </p>
      )}
      <Button
        type="submit"
        variant="destructive"
        disabled={typed !== project.name || remove.isPending}
      >
        {remove.isPending ? "Deleting…" : "Delete project"}
      </Button>
    </form>
  );
}
