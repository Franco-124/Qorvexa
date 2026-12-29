import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The production image runs the self-contained server in .next/standalone.
  output: "standalone",
  poweredByHeader: false,
  // The policy of scripts is in proxy.ts, because it changes with each request.
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "same-origin" },
      ],
    },
  ],
  turbopack: {
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
};

export default nextConfig;
