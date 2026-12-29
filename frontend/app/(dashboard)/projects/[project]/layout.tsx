"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { useProject } from "@/components/project-provider";
import { EmptyNotice, ErrorNotice, LoadingNotice } from "@/components/ui/notice";

/** Shows its pages only once the project of the address is known. */
export default function ProjectLayout({ children }: { children: ReactNode }) {
  const { project, isPending, error, retry } = useProject();
  if (isPending) return <LoadingNotice />;
  if (error) return <ErrorNotice error={error} onRetry={retry} />;
  if (project) return children;
  return (
    <EmptyNotice title="Project not found">
      It was deleted, or its address is wrong.{" "}
      <Link href="/settings/projects" className="text-primary underline">
        See all projects
      </Link>
    </EmptyNotice>
  );
}
