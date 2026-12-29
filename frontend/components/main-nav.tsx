"use client";

import { NavLinks } from "@/components/nav-links";
import { useProject } from "@/components/project-provider";
import { projectPath } from "@/lib/project-path";

const SECTIONS = [
  { label: "Overview", section: "overview" },
  { label: "Traces", section: "traces" },
  { label: "Models", section: "models" },
  { label: "Agents", section: "agents" },
  { label: "Workflows", section: "workflows" },
];

export function MainNav() {
  const { project } = useProject();
  const links = project
    ? SECTIONS.map(({ label, section }) => ({ label, href: projectPath(project.slug, section) }))
    : [];
  return (
    <NavLinks
      label="Main"
      links={[...links, { label: "Settings", href: "/settings/projects", root: "/settings" }]}
      className="max-md:order-last max-md:w-full md:flex-1 md:flex-col"
    />
  );
}
