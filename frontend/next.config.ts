import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The production image runs the self-contained server in .next/standalone.
  output: "standalone",
  poweredByHeader: false,
  turbopack: {
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
};

export default nextConfig;
