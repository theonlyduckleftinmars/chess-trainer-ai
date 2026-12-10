import { build, type Plugin } from "vite";
import { afterEach, describe, expect, it, vi } from "vitest";
import viteConfig from "./vite.config.ts";
import { deployFiles, headersFile, HSTS } from "./deploy-files.ts";
import { securityHeaders } from "./security-headers.ts";

const SUPABASE_URL = "https://abc.supabase.co";
const API_URL = "https://api.example.com";
const SETTINGS = {
  VITE_SUPABASE_URL: SUPABASE_URL,
  VITE_SUPABASE_PUBLISHABLE_KEY: "sb_publishable_placeholder",
  VITE_API_URL: API_URL,
};

function parseBlock(block: string) {
  const [rule, ...lines] = block.trimEnd().split("\n");
  const headers: Record<string, string> = {};
  for (const line of lines) {
    expect(line).toMatch(/^ {2}[A-Za-z-]+: \S/);
    const [name, ...value] = line.trim().split(": ");
    headers[name] = value.join(": ");
  }
  return { rule, headers };
}

function parseHeadersFile(text: string) {
  return parseBlock(text.split("\n\n")[0]);
}

const entry: Plugin = {
  name: "virtual-entry",
  resolveId: (id) => (id === "virtual:entry" ? "\0virtual:entry" : undefined),
  load: (id) => (id === "\0virtual:entry" ? "export default 1;" : undefined),
};

async function buildHeadersFile(env: Record<string, string>) {
  for (const [name, value] of Object.entries({
    VITE_SUPABASE_URL: "",
    VITE_SUPABASE_PUBLISHABLE_KEY: "",
    VITE_API_URL: "",
    ...env,
  })) {
    vi.stubEnv(name, value);
  }
  const built = await build({
    configFile: false,
    envDir: false,
    logLevel: "silent",
    plugins: [entry, deployFiles()],
    build: { write: false, rollupOptions: { input: "virtual:entry" } },
  });
  const outputs = (Array.isArray(built) ? built : [built]).flatMap((result) =>
    "output" in result ? result.output : [],
  );
  const file = outputs.find((output) => output.fileName === "_headers");
  return file?.type === "asset" ? String(file.source) : undefined;
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("the _headers file", () => {
  it("holds exactly the security headers plus HSTS, for every path", () => {
    const { rule, headers } = parseHeadersFile(
      headersFile(SUPABASE_URL, API_URL),
    );

    expect(rule).toBe("/*");
    expect(headers).toEqual({
      ...securityHeaders(SUPABASE_URL, API_URL),
      "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    });
    expect(HSTS).toBe("max-age=31536000; includeSubDomains");
  });

  it("caches everything under /assets/ for a year, as immutable, in a block of its own", () => {
    const text = headersFile(SUPABASE_URL, API_URL);

    const blocks = text.trimEnd().split("\n\n").map(parseBlock);

    expect(blocks.map((block) => block.rule)).toEqual(["/*", "/assets/*"]);
    expect(blocks[1].headers).toEqual({
      "Cache-Control": "public, max-age=31536000, immutable",
    });
  });

  it("is emitted by a real build and matches the preview server's headers", async () => {
    const text = await buildHeadersFile(SETTINGS);

    const { headers } = parseHeadersFile(text ?? "");

    expect(headers).toEqual({
      ...securityHeaders(SUPABASE_URL, API_URL),
      "Strict-Transport-Security": HSTS,
    });
    expect(headers["Content-Security-Policy"]).toContain(
      `connect-src 'self' ${SUPABASE_URL} ${API_URL}`,
    );
    expect(text).toContain(
      "\n\n/assets/*\n  Cache-Control: public, max-age=31536000, immutable\n",
    );
  }, 60_000);

  it.each(Object.keys(SETTINGS))(
    "fails the build when %s is missing or empty",
    async (name) => {
      await expect(
        buildHeadersFile({ ...SETTINGS, [name]: "" }),
      ).rejects.toThrow(new RegExp(`${name}\\b`));
    },
    60_000,
  );

  it("is registered by the project's Vite config for builds only", async () => {
    const config = await viteConfig({
      mode: "production",
      command: "build",
    } as never);
    const plugin = (config.plugins as Plugin[])
      .flat()
      .find((p) => p.name === "chess-coach-deploy-files");

    expect(plugin?.apply).toBe("build");
  });
});
