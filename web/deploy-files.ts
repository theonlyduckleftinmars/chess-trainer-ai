import type { Plugin } from "vite";
import { securityHeaders } from "./security-headers.ts";

export const HSTS = "max-age=31536000; includeSubDomains";

const REQUIRED_SETTINGS = [
  "VITE_SUPABASE_URL",
  "VITE_SUPABASE_PUBLISHABLE_KEY",
  "VITE_API_URL",
] as const;

export function headersFile(
  supabaseUrl: string | undefined,
  apiUrl: string | undefined,
): string {
  const headers = {
    ...securityHeaders(supabaseUrl, apiUrl),
    "Strict-Transport-Security": HSTS,
  };
  const lines = Object.entries(headers).map(
    ([name, value]) => `  ${name}: ${value}`,
  );
  return ["/*", ...lines, ""].join("\n");
}

export function deployFiles(): Plugin {
  let env: Record<string, string | undefined> = {};
  return {
    name: "chess-coach-deploy-files",
    apply: "build",
    configResolved(config) {
      env = config.env;
      const missing = REQUIRED_SETTINGS.filter((name) => !env[name]);
      if (missing.length > 0) {
        throw new Error(
          `The build needs ${missing.join(", ")}: without them the app starts as a blank page.`,
        );
      }
    },
    generateBundle() {
      this.emitFile({
        type: "asset",
        fileName: "_headers",
        source: headersFile(env.VITE_SUPABASE_URL, env.VITE_API_URL),
      });
    },
  };
}
