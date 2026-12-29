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
