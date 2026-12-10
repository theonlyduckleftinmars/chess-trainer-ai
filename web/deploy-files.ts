import type { Plugin } from "vite";
import { securityHeaders } from "./security-headers.ts";

export const HSTS = "max-age=31536000; includeSubDomains";
const ASSET_CACHE = "public, max-age=31536000, immutable";

const REQUIRED_SETTINGS = [
  "VITE_SUPABASE_URL",
  "VITE_SUPABASE_PUBLISHABLE_KEY",
  "VITE_API_URL",
] as const;

function headerBlock(rule: string, headers: Record<string, string>) {
  const lines = Object.entries(headers).map(
    ([name, value]) => `  ${name}: ${value}`,
  );
  return [rule, ...lines, ""].join("\n");
}

export function headersFile(
  supabaseUrl: string | undefined,
  apiUrl: string | undefined,
): string {
  const headers = {
    ...securityHeaders(supabaseUrl, apiUrl),
    "Strict-Transport-Security": HSTS,
  };
  return [
    headerBlock("/*", headers),
    headerBlock("/assets/*", { "Cache-Control": ASSET_CACHE }),
  ].join("\n");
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
