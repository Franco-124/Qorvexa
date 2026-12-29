import type { Metadata } from "next";

import { ProjectsPanel } from "./projects-panel";

export const metadata: Metadata = { title: "Projects" };

export default function ProjectsPage() {
  return <ProjectsPanel />;
}
