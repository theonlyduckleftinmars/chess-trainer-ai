import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { build, type Plugin } from "vite";
import { afterEach, describe, expect, it, vi } from "vitest";
import viteConfig from "./vite.config.ts";
import { deployFiles, headersFile, HSTS } from "./deploy-files.ts";
import { securityHeaders } from "./security-headers.ts";

const SUPABASE_URL = "https://abc.supabase.co";
const API_URL = "https://api.example.com";
const ASSET_CACHE = "public, max-age=31536000, immutable";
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

function fileRules(text: string | undefined) {
  return (text ?? "")
    .trimEnd()
    .split("\n\n")
    .slice(1)
    .map((block) => parseBlock(block).rule);
}

function parseHeadersFile(text: string) {
  return parseBlock(text.split("\n\n")[0]);
}

const entry: Plugin = {
  name: "virtual-entry",
  resolveId: (id) => (id === "virtual:entry" ? "\0virtual:entry" : undefined),
  load: (id) => (id === "\0virtual:entry" ? "export default 1;" : undefined),
};

const projects: string[] = [];

async function writeProject(files: Record<string, string | Uint8Array>) {
  const dir = await mkdtemp(join(tmpdir(), "deploy-files-"));
  projects.push(dir);
  await Promise.all(
    Object.entries(files).map(([name, data]) =>
      writeFile(join(dir, name), data),
    ),
  );
  return dir;
}

const APP_FILES = {
  "entry.js":
    'import "./style.css";\nimport icon from "./icon.png";\nconsole.log(icon, () => import("./lazy.js"));\n',
  "lazy.js": "export default 2;\n",
  "style.css": "body { color: red; }\n",
  "icon.png": new Uint8Array([137, 80, 78, 71, 1, 2, 3]),
};

async function buildDeploy(
  env: Record<string, string>,
  project?: string,
  { input = "entry.js", plugins = [] as Plugin[] } = {},
) {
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
    ...(project ? { root: project } : {}),
    plugins: project
      ? [...plugins, deployFiles()]
      : [entry, ...plugins, deployFiles()],
    build: {
      write: false,
      assetsInlineLimit: 0,
      rollupOptions: {
        input: project ? join(project, input) : "virtual:entry",
      },
    },
  });
  const outputs = (Array.isArray(built) ? built : [built]).flatMap((result) =>
    "output" in result ? result.output : [],
  );
  const file = outputs.find((output) => output.fileName === "_headers");
  return {
    text: file?.type === "asset" ? String(file.source) : undefined,
    files: outputs.map((output) => output.fileName),
    assets: outputs
      .map((output) => output.fileName)
      .filter((name) => name.startsWith("assets/")),
  };
}

async function buildHeadersFile(env: Record<string, string>) {
  return (await buildDeploy(env)).text;
}

afterEach(async () => {
  vi.unstubAllEnvs();
  await Promise.all(
    projects.splice(0).map((dir) => rm(dir, { recursive: true, force: true })),
  );
});

describe("the _headers file", () => {
  it("holds exactly the security headers plus HSTS, for every path", () => {
    const { rule, headers } = parseHeadersFile(
      headersFile(SUPABASE_URL, API_URL, []),
    );

    expect(rule).toBe("/*");
    expect(headers).toEqual({
      ...securityHeaders(SUPABASE_URL, API_URL),
      "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    });
    expect(HSTS).toBe("max-age=31536000; includeSubDomains");
  });

  it("caches each named asset file for a year, as immutable, in a block of its own, sorted", () => {
    const text = headersFile(SUPABASE_URL, API_URL, [
      "assets/index-b2.js",
      "assets/chunk-a1.js",
      "assets/index-c3.css",
    ]);

    const blocks = text.trimEnd().split("\n\n").map(parseBlock);

    expect(blocks.map((block) => block.rule)).toEqual([
      "/*",
      "/assets/chunk-a1.js",
      "/assets/index-b2.js",
      "/assets/index-c3.css",
    ]);
    for (const block of blocks.slice(1)) {
      expect(block.headers).toEqual({ "Cache-Control": ASSET_CACHE });
    }
    expect(text).not.toContain("/assets/*");
  });

  it.each([
    "assets/my icon.png",
    "assets/a*b.js",
    "assets/:id.js",
    "assets/a?b.js",
    "assets/a#b.js",
    "assets/caf\u00e9.png",
  ])("fails the build for the asset name %s", (name) => {
    const act = () => headersFile(SUPABASE_URL, API_URL, [name]);

    expect(act).toThrow(name);
    expect(act).toThrow(/letters, digits/);
  });

  it("allows 100 rules and fails the build for 101", () => {
    const names = (count: number) =>
      Array.from({ length: count }, (_, i) => `assets/chunk-${i}.js`);

    const ok = headersFile(SUPABASE_URL, API_URL, names(99));

    expect(ok.trimEnd().split("\n\n")).toHaveLength(100);
    expect(() => headersFile(SUPABASE_URL, API_URL, names(100))).toThrow(
      /101 rules.*at most 100/,
    );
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
  }, 60_000);

  it("holds one rule for each file a real build puts under assets/, and for no other path", async () => {
    const project = await writeProject(APP_FILES);

    const { text, assets } = await buildDeploy(SETTINGS, project);

    const [, ...fileBlocks] = (text ?? "")
      .trimEnd()
      .split("\n\n")
      .map(parseBlock);
    expect(assets.map((name) => name.split(".").pop()).sort()).toEqual([
      "css",
      "js",
      "js",
      "png",
    ]);
    expect(fileBlocks.map((block) => block.rule)).toEqual(
      assets.map((name) => `/${name}`).sort(),
    );
    for (const block of fileBlocks) {
      expect(block.rule).not.toMatch(/[*:]/);
      expect(block.headers).toEqual({ "Cache-Control": ASSET_CACHE });
    }
    expect(text).not.toContain("/assets/*");
  }, 60_000);

  it("holds no rule for a lazy chunk that only imports CSS, which the build deletes", async () => {
    const project = await writeProject({
      "entry.js": 'console.log(() => import("./only.css"));\n',
      "only.css": "body { color: red; }\n",
    });

    const { text, assets } = await buildDeploy(SETTINGS, project);

    expect(assets.map((name) => name.split(".").pop()).sort()).toEqual([
      "css",
      "js",
    ]);
    expect(fileRules(text)).toEqual(assets.map((name) => `/${name}`).sort());
  }, 60_000);

  it("holds no rule for index.html or a file a plugin emits outside assets/", async () => {
    const emitRobots: Plugin = {
      name: "emit-robots",
      buildStart() {
        this.emitFile({
          type: "asset",
          fileName: "robots.txt",
          source: "User-agent: *\n",
        });
      },
    };
    const project = await writeProject({
      ...APP_FILES,
      "index.html":
        '<!doctype html><script type="module" src="./entry.js"></script>',
    });

    const { text, files, assets } = await buildDeploy(SETTINGS, project, {
      input: "index.html",
      plugins: [emitRobots],
    });

    expect(files).toEqual(expect.arrayContaining(["index.html", "robots.txt"]));
    expect(fileRules(text)).toEqual(assets.map((name) => `/${name}`).sort());
  }, 60_000);

  it("fails a real build whose asset name would not be a safe rule path", async () => {
    const project = await writeProject({
      ...APP_FILES,
      "entry.js": APP_FILES["entry.js"].replace("icon.png", "my icon.png"),
      "my icon.png": APP_FILES["icon.png"],
    });

    await expect(buildDeploy(SETTINGS, project)).rejects.toThrow(
      /my icon.*letters, digits/,
    );
  }, 60_000);

  it("fails a real build that would need more than 100 rules", async () => {
    const lazy = Array.from({ length: 100 }, (_, i) => i);
    const project = await writeProject({
      "entry.js": `console.log(${lazy.map((i) => `() => import("./lazy-${i}.js")`).join(", ")});\n`,
      ...Object.fromEntries(
        lazy.map((i) => [`lazy-${i}.js`, `export default ${i};\n`]),
      ),
    });

    await expect(buildDeploy(SETTINGS, project)).rejects.toThrow(
      /rules.*at most 100/,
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
