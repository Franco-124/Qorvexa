"use client";

import { useId, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { errorMessage, fieldErrors } from "@/lib/api";
import { useUpdateProject, type Project, type ProjectChanges } from "@/lib/projects";

const MAX_RETENTION_DAYS = 3650;

/** Sends only what the admin changed, so a stale page does not undo another change. */
export function changesOf(project: Project, form: FormData): ProjectChanges {
  const name = String(form.get("name")).trim();
  const days = String(form.get("retention_days"));
  const retention = days === "" ? null : Number(days);
  const capture = form.has("content_capture_enabled");
  return {
    ...(name !== project.name && { name }),
    ...(retention !== project.retention_days && { retention_days: retention }),
    ...(capture !== project.content_capture_enabled && { content_capture_enabled: capture }),
  };
}

function retentionHint({ retention_days, effective_retention_days: days }: Project): string {
  const fallback = retention_days === null && days > 0 ? ` (${days} days)` : "";
  return `Older traces are deleted for good. 0 keeps them forever. Empty uses the server default${fallback}.`;
}

export function SettingsForm({ project }: { project: Project }) {
  const update = useUpdateProject(project.id);
  const captureId = useId();
  const fields = fieldErrors(update.error);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    update.mutate(changesOf(project, new FormData(event.currentTarget)));
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <Field
        label="Name"
        name="name"
        required
        maxLength={120}
        defaultValue={project.name}
        error={fields.name}
      />
      <Field
        label="Keep traces for (days)"
        name="retention_days"
        type="number"
        min={0}
        max={MAX_RETENTION_DAYS}
        step={1}
        defaultValue={project.retention_days ?? ""}
        hint={retentionHint(project)}
        error={fields.retention_days}
      />
      <div className="flex gap-3">
        <input
          id={captureId}
          type="checkbox"
          name="content_capture_enabled"
          defaultChecked={project.content_capture_enabled}
          aria-describedby={`${captureId}-note`}
          className="mt-1 size-4 accent-primary"
        />
        <div className="space-y-1">
          <label htmlFor={captureId} className="text-sm font-medium">
            Store prompts and completions
          </label>
          <p id={`${captureId}-note`} className="text-sm text-muted-foreground">
            They can hold personal data. The SDK must also be configured with{" "}
            <code>capture_content=True</code>.
          </p>
        </div>
      </div>
      {update.error && (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(update.error)}
        </p>
      )}
      {update.isSuccess && (
        <p role="status" className="text-sm text-success">
          Settings saved.
        </p>
      )}
      <Button type="submit" disabled={update.isPending}>
        {update.isPending ? "Saving…" : "Save settings"}
      </Button>
    </form>
  );
}
