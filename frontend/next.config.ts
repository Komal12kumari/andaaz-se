import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Set by frontend/Dockerfile. `npm start` needs the ordinary output.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  outputFileTracingRoot: path.resolve(__dirname, ".."),
  turbopack: {
    // Allows importing the shared demo fixtures from ../sample-data.
    root: path.resolve(__dirname, ".."),
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
