import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    react(),
    {
      name: "opelang-static-worker",
      generateBundle() {
        this.emitFile({
          type: "asset",
          fileName: "server/index.js",
          source: `export default {
  async fetch(request, env) {
    const response = await env.ASSETS.fetch(request);
    if (response.status !== 404) return response;
    const url = new URL(request.url);
    url.pathname = "/";
    return env.ASSETS.fetch(new Request(url, request));
  },
};\n`,
        });
      },
    },
  ],
  server: {
    host: "127.0.0.1",
  },
  test: {
    include: ["src/**/*.test.ts"],
  },
});
