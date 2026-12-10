import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv, type Plugin } from "vite";
import { configDefaults, defineConfig } from "vitest/config";
import { deployFiles } from "./deploy-files.ts";
import { APP_NAME } from "./src/lib/appName.ts";
import { securityHeaders } from "./security-headers.ts";

const appName = (): Plugin => ({
  name: "app-name",
  transformIndexHtml: {
    order: "pre",
    handler: (html) => html.replaceAll("%APP_NAME%", APP_NAME),
  },
});

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "VITE_");
  return {
    plugins: [react(), tailwindcss(), appName(), deployFiles()],
    resolve: { tsconfigPaths: true },
    server: { port: 5173, strictPort: true },
    preview: {
      port: 4173,
      strictPort: true,
      headers: securityHeaders(env.VITE_SUPABASE_URL, env.VITE_API_URL),
    },
    test: {
      environment: "jsdom",
      setupFiles: ["src/test/setup.ts"],
      exclude: [...configDefaults.exclude, "e2e/**"],
      mockReset: true,
      env: {
        VITE_SUPABASE_URL: "http://localhost:54321",
        VITE_SUPABASE_PUBLISHABLE_KEY: "test-publishable-key",
        VITE_API_URL: "http://localhost:8000",
      },
      coverage: {
        provider: "v8",
        include: ["src/**/*.{ts,tsx}"],
        exclude: [
          "src/main.tsx",
          "src/test/**",
          "src/**/*.d.ts",
          "src/**/*.test.{ts,tsx}",
        ],
        reporter: [["text", { skipFull: false }]],
        thresholds: { statements: 80, branches: 80, functions: 80, lines: 80 },
      },
    },
  };
});
