import { defineConfig } from "@playwright/test";
import { HARNESS_PAGE, HARNESS_URL } from "./e2e/harnessUrl.ts";

const baseURL = "http://localhost:4173";

export default defineConfig({
  testDir: "e2e",
  testIgnore: "stack/**",
  workers: 1,
  reporter: "list",
  use: { baseURL, channel: "chrome" },
  projects: [
    { name: "light", use: { colorScheme: "light" } },
    { name: "dark", use: { colorScheme: "dark" } },
  ],
  webServer: [
    {
      command: "npm run build && npm run preview",
      url: baseURL,
      env: {
        VITE_SUPABASE_URL: "http://localhost:54399",
        VITE_SUPABASE_PUBLISHABLE_KEY: "placeholder",
        VITE_API_URL: "http://localhost:54398",
      },
    },
    {
      command: `npm run harness -- --port ${new URL(HARNESS_URL).port}`,
      url: HARNESS_PAGE,
    },
  ],
});
