import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";

/** API_CONTRACTS §4. */
export type Project = {
  id: string;
  name: string;
  slug: string;
  content_capture_enabled: boolean;
  retention_days: number | null;
  effective_retention_days: number;
  created_at: string;
  updated_at: string;
};

const PROJECTS = ["projects"];

export function useProjectList() {
  return useQuery({
    queryKey: PROJECTS,
    queryFn: ({ signal }) => api<{ data: Project[] }>("/projects", { signal }),
    select: ({ data }) => data,
  });
}

export function useCreateProject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string }) =>
      api<Project>("/projects", { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: PROJECTS }),
  });
}

/** Only the fields that are present change. */
export type ProjectChanges = Partial<
  Pick<Project, "name" | "content_capture_enabled" | "retention_days">
>;

export function useUpdateProject(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: ProjectChanges) =>
      api<Project>(`/projects/${projectId}`, { method: "PATCH", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: PROJECTS, exact: true }),
  });
}

export function useDeleteProject(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api(`/projects/${projectId}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: PROJECTS, exact: true }),
  });
}
