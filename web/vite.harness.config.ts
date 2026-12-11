import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { securityHeaders } from "./security-headers.ts";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { tsconfigPaths: true },
  build: {
    outDir: "dist-harness",
    emptyOutDir: true,
    rollupOptions: { input: "e2e/harness/index.html" },
  },
  preview: {
    port: 4174,
    strictPort: true,
    headers: securityHeaders(undefined, undefined),
  },
});
