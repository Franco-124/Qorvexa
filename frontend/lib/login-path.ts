const HOME = "/";

/** Login URL that returns to `path` afterwards. */
export function loginPath(path: string): string {
  return path === HOME ? "/login" : `/login?next=${encodeURIComponent(path)}`;
}

/** The page to open after login. Anything that is not a path of this site becomes the home. */
export function safeNextPath(next: string | undefined): string {
  if (!next?.startsWith("/")) return HOME;
  const base = "http://dashboard.invalid";
  // Parsed as a browser does: `//host` and `/\host` are other sites, not paths.
  const url = URL.canParse(next, base) ? new URL(next, base) : null;
  if (url?.origin !== base) return HOME;
  const path = url.pathname + url.search + url.hash;
  return path.startsWith("//") ? HOME : path;
}
