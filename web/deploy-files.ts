import type { Plugin } from "vite";
import { securityHeaders } from "./security-headers.ts";

export const HSTS = "max-age=31536000; includeSubDomains";
const ASSET_CACHE = "public, max-age=31536000, immutable";
const ASSET_PREFIX = "assets/";
const SAFE_ASSET_NAME = /^[A-Za-z0-9._/-]+$/;
const MAX_RULES = 100;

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
  assetNames: readonly string[],
): string {
  const unsafe = assetNames.find((name) => !SAFE_ASSET_NAME.test(name));
  if (unsafe !== undefined) {
    throw new Error(
      `The build wrote the asset "${unsafe}", whose name has a character other than letters, digits, ".", "_", "-" or "/". Each asset gets its own cache rule in dist/_headers, and Cloudflare reads "*", ":" and some other characters in a rule path as patterns, so the rule would match other files or none. Rename the source file.`,
    );
  }
  const ruleCount = assetNames.length + 1;
  if (ruleCount > MAX_RULES) {
    throw new Error(
      `dist/_headers would hold ${ruleCount} rules, but Cloudflare allows at most ${MAX_RULES} per file. It needs one rule for "/*" and one for each of the ${assetNames.length} files under assets/. Do not merge lazy chunks to get under the limit: bring this case back for a ruling.`,
    );
  }
  const headers = {
    ...securityHeaders(supabaseUrl, apiUrl),
    "Strict-Transport-Security": HSTS,
  };
  return [
    headerBlock("/*", headers),
    ...[...assetNames]
      .sort()
      .map((name) => headerBlock(`/${name}`, { "Cache-Control": ASSET_CACHE })),
  ].join("\n");
}

export function deployFiles(): Plugin {
  let env: Record<string, string | undefined> = {};
  return {
    name: "chess-coach-deploy-files",
    apply: "build",
    enforce: "post",
    configResolved(config) {
      env = config.env;
      const missing = REQUIRED_SETTINGS.filter((name) => !env[name]);
      if (missing.length > 0) {
        throw new Error(
          `The build needs ${missing.join(", ")}: without them the app starts as a blank page.`,
        );
      }
    },
    generateBundle(_options, bundle) {
      const assetNames = Object.keys(bundle).filter((name) =>
        name.startsWith(ASSET_PREFIX),
      );
      this.emitFile({
        type: "asset",
        fileName: "_headers",
        source: headersFile(
          env.VITE_SUPABASE_URL,
          env.VITE_API_URL,
          assetNames,
        ),
      });
    },
  };
}
