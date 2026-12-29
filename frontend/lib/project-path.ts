/** The address of a section of a project, such as `/projects/support-agent/overview`. */
export function projectPath(slug: string, section = "overview"): string {
  return `/projects/${slug}/${section}`;
}

/** The section of an address of a project, without what comes after it. */
export function sectionOf(pathname: string): string | null {
  return /^\/projects\/[^/]+\/([^/]+)/.exec(pathname)?.[1] ?? null;
}
