import { execFileSync } from "node:child_process";
import { defineConfig } from "@playwright/test";

const SITE_URL = "http://localhost:5173";
const API_PORT = 54398;
const API_URL = `http://127.0.0.1:${API_PORT}`;
const UV_RUN = "uv run --env-file ../.env";

const status = JSON.parse(
  execFileSync("npx", ["--yes", "supabase@3.5.0", "status", "-o", "json"], {
    cwd: "..",
    encoding: "utf8",
    stdio: ["ignore", "pipe", "inherit"],
  }),
) as {
  API_URL: string;
  PUBLISHABLE_KEY: string;
  MAILPIT_URL: string;
  DB_URL: string;
};

process.env.MAILPIT_URL = status.MAILPIT_URL;
process.env.DB_URL = status.DB_URL;
process.env.SUPABASE_API_URL = status.API_URL;
process.env.API_URL = API_URL;

const backend = {
  cwd: "../backend",
  gracefulShutdown: { signal: "SIGTERM", timeout: 10_000 },
  env: {
    ENVIRONMENT: "development",
    SUPABASE_URL: status.API_URL,
    SUPABASE_PUBLISHABLE_KEY: status.PUBLISHABLE_KEY,
    WEB_ORIGIN: SITE_URL,
  },
} as const;

export default defineConfig({
  testDir: "e2e/stack",
  globalTeardown: "./e2e/stack/teardown.ts",
  workers: 1,
  reporter: "list",
  use: { baseURL: SITE_URL, channel: "chrome" },
  webServer: [
    {
      ...backend,
      name: "API",
      command: `${UV_RUN} uvicorn app.main:app_from_env --factory --host 127.0.0.1 --port ${API_PORT} --no-access-log --no-proxy-headers`,
      url: `${API_URL}/health`,
    },
    {
      ...backend,
      name: "Worker",
      command: `${UV_RUN} python -m stack_tests.saved_worker`,
      wait: { stdout: /Listening on/ },
    },
    {
      name: "Web",
      command: "npm run build && npm run preview -- --port 5173",
      url: SITE_URL,
      env: {
        VITE_SUPABASE_URL: status.API_URL,
        VITE_SUPABASE_PUBLISHABLE_KEY: status.PUBLISHABLE_KEY,
        VITE_API_URL: API_URL,
      },
    },
  ],
});
