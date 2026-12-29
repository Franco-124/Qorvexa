import { NextResponse, type NextRequest } from "next/server";

import { loginPath } from "@/lib/login-path";

const DEFAULT_BACKEND_URL = "http://localhost:8000";
const SESSION_COOKIE = "qorvexa_session";

/**
 * Forwards `/api/*` to the backend, so the browser only talks to one origin and the session
 * cookie stays first-party. Pages without a session cookie go to the login.
 *
 * The forwarding lives here and not in the `rewrites` of `next.config.ts` because those are fixed
 * at build time, and one published image must work with any backend address.
 */
export function proxy(request: NextRequest): NextResponse {
  const { pathname, search } = request.nextUrl;
  if (pathname === "/api" || pathname.startsWith("/api/")) {
    return forwardToBackend(pathname, search);
  }
  // Only a shortcut: the backend validates the session on every request that returns data.
  if (pathname === "/login" || request.cookies.has(SESSION_COOKIE)) {
    return NextResponse.next();
  }
  return NextResponse.redirect(new URL(loginPath(pathname + search), request.nextUrl.origin));
}

function forwardToBackend(pathname: string, search: string): NextResponse {
  const target = new URL(process.env.QORVEXA_BACKEND_URL || DEFAULT_BACKEND_URL);
  // Assigned, not resolved against the base, so that a path can never change the host.
  target.pathname = pathname;
  target.search = search;
  return NextResponse.rewrite(target);
}

// Everything except build assets and the public brand files.
export const config = { matcher: "/((?!_next/|icon\\.svg|qorvexa-mark\\.svg).*)" };
