import { NextResponse, type NextRequest } from "next/server";

const DEFAULT_BACKEND_URL = "http://localhost:8000";

/**
 * Forwards `/api/*` to the backend, so the browser only talks to one origin and the session
 * cookie stays first-party.
 *
 * It lives here and not in the `rewrites` of `next.config.ts` because those are fixed at build
 * time, and one published image must work with any backend address.
 */
export function proxy(request: NextRequest): NextResponse {
  const { pathname, search } = request.nextUrl;
  const target = new URL(process.env.QORVEXA_BACKEND_URL || DEFAULT_BACKEND_URL);
  // Assigned, not resolved against the base: a path such as `//host/x` cannot change the host.
  target.pathname = pathname;
  target.search = search;
  return NextResponse.rewrite(target);
}

export const config = { matcher: "/api/:path*" };
