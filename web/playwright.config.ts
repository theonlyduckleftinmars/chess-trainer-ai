import { defineConfig } from "@playwright/test";

const baseURL = "http://localhost:4173";

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  reporter: "list",
  use: { baseURL, channel: "chrome" },
  webServer: {
    command: "npm run build && npm run preview",
    url: baseURL,
    env: {
      VITE_SUPABASE_URL: "http://localhost:54399",
      VITE_SUPABASE_PUBLISHABLE_KEY: "e2e-publishable-key",
    },
  },
});
