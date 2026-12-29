"use client";

import type { FormEvent } from "react";

import { CodeBlock } from "@/components/code-block";
import { ConfirmButton } from "@/components/confirm-button";
import { useProject } from "@/components/project-provider";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";
import { errorMessage, fieldErrors } from "@/lib/api";
import { useApiKeys, useCreateApiKey, useRevokeApiKey, type ApiKey } from "@/lib/api-keys";
import { formatDateTime } from "@/lib/format";

import { SdkSnippet } from "./sdk-snippet";

export function ApiKeysPanel() {
  const { project, isPending, error, retry } = useProject();
  if (isPending) return <LoadingNotice />;
  if (error) return <ErrorNotice error={error} onRetry={retry} />;
  if (!project) return <EmptyNotice title="Create a project first" />;
  return (
    <div className="max-w-2xl space-y-6">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold">API keys</h1>
        <p className="text-sm text-muted-foreground">
          Keys only send data to {project.name}. They cannot read anything.
        </p>
      </div>
      {/* The key drops the state, and with it the secret, when the project changes. */}
      <CreateKeyForm key={project.id} projectId={project.id} />
      <KeyList projectId={project.id} />
      <SdkSnippet />
    </div>
  );
}

function CreateKeyForm({ projectId }: { projectId: string }) {
  const create = useCreateApiKey(projectId);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    create.mutate(String(new FormData(event.currentTarget).get("name")));
  }

  if (create.data) {
    return (
      <section role="status" className="space-y-3 rounded-lg border border-primary p-4">
        <h2 className="font-semibold">Copy the key now</h2>
        <p className="text-sm text-muted-foreground">
          It is shown only this once. If you lose it, create another one and revoke this one.
        </p>
        <CodeBlock label={create.data.name} code={create.data.secret} />
        <Button onClick={() => create.reset()}>I have saved it</Button>
      </section>
    );
  }
  return (
    <form onSubmit={submit} className="max-w-md space-y-4">
      <Field
        label="Name"
        name="name"
        required
        maxLength={120}
        hint="Where it will be used, for example production-api."
        error={fieldErrors(create.error).name}
      />
      {create.error && (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(create.error)}
        </p>
      )}
      <Button type="submit" disabled={create.isPending}>
        {create.isPending ? "Creating…" : "Create key"}
      </Button>
    </form>
  );
}

function KeyList({ projectId }: { projectId: string }) {
  const { data: keys, isPending, error, refetch } = useApiKeys(projectId);
  if (isPending) return <LoadingNotice />;
  if (error) return <ErrorNotice error={error} onRetry={() => void refetch()} />;
  if (keys.length === 0) return <EmptyNotice title="No API keys yet" />;
  return (
    <ul className="divide-y rounded-lg border bg-card">
      {keys.map((key) => (
        <KeyRow key={key.id} projectId={projectId} apiKey={key} />
      ))}
    </ul>
  );
}

function KeyRow({ projectId, apiKey }: { projectId: string; apiKey: ApiKey }) {
  const revoke = useRevokeApiKey(projectId);
  const { name, prefix, created_at, last_used_at, revoked_at } = apiKey;
  return (
    <li className="flex flex-wrap items-center gap-3 p-3 text-sm">
      <div className="min-w-0 flex-1 space-y-0.5">
        <p className="truncate font-medium">{name}</p>
        <p className="font-mono text-xs text-muted-foreground">qvx_{prefix}_…</p>
        <p className="text-xs text-muted-foreground">
          Created {formatDateTime(created_at)} ·{" "}
          {last_used_at ? `Last used ${formatDateTime(last_used_at)}` : "Never used"}
        </p>
        {revoke.error && (
          <p role="alert" className="text-xs text-destructive">
            {errorMessage(revoke.error)}
          </p>
        )}
      </div>
      {revoked_at ? (
        <span className="text-xs text-muted-foreground">Revoked {formatDateTime(revoked_at)}</span>
      ) : (
        <ConfirmButton
          label="Revoke"
          accessibleLabel={`Revoke ${name}`}
          question="Applications that use it stop sending data at once."
          pending={revoke.isPending}
          onConfirm={() => revoke.mutate(apiKey.id)}
        />
      )}
    </li>
  );
}
