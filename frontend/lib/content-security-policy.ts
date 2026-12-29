/**
 * The policy of one page. Only its own scripts run, and no other site can show it in a frame.
 *
 * Styles allow `unsafe-inline` because the charts set `style` attributes, which cannot have a nonce.
 */
export function contentSecurityPolicy(nonce: string): string {
  // React uses `eval` for its error messages, only in development.
  const development = process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : "";
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${development}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}
