"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useProject } from "@/components/project-provider";
import { ErrorNotice, LoadingNotice } from "@/components/ui/notice";
import { projectPath } from "@/lib/project-path";

/** Opens the last project, or the settings when there is none yet. */
export default function HomePage() {
  const { project, isPending, error, retry } = useProject();
  const router = useRouter();
  const target = project ? projectPath(project.slug) : "/settings/projects";

  useEffect(() => {
    if (!isPending && !error) router.replace(target);
  }, [isPending, error, target, router]);

  return error ? <ErrorNotice error={error} onRetry={retry} /> : <LoadingNotice />;
}
