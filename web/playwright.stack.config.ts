import { execFileSync } from "node:child_process";
import { defineConfig } from "@playwright/test";
import { API_ORIGIN } from "./e2e/fakeApi";

const SITE_URL = "http://localhost:5173";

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

export default defineConfig({
  testDir: "e2e/stack",
  workers: 1,
  reporter: "list",
  use: { baseURL: SITE_URL, channel: "chrome" },
  webServer: {
    command: "npm run build && npm run preview -- --port 5173",
    url: SITE_URL,
    env: {
      VITE_SUPABASE_URL: status.API_URL,
      VITE_SUPABASE_PUBLISHABLE_KEY: status.PUBLISHABLE_KEY,
      VITE_API_URL: API_ORIGIN,
    },
  },
});
