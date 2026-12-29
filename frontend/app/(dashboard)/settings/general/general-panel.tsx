"use client";

import { useProject } from "@/components/project-provider";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";

import { DeleteProject } from "./delete-project";
import { SettingsForm } from "./settings-form";

export function GeneralPanel() {
  const { project, isPending, error, retry } = useProject();
  if (isPending) return <LoadingNotice />;
  if (error) return <ErrorNotice error={error} onRetry={retry} />;
  if (!project) return <EmptyNotice title="Create a project first" />;
  // The key starts both forms again when the project changes.
  return (
    <div key={project.id} className="max-w-xl space-y-10">
      <div className="space-y-6">
        <h1 className="text-xl font-semibold">Settings of {project.name}</h1>
        <SettingsForm project={project} />
      </div>
      <DeleteProject project={project} />
    </div>
  );
}
