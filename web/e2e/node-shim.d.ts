// @types/node is not a dependency, so this declares only what the stack flows and the deploy-files test use.
declare const process: { env: Record<string, string | undefined> };

declare module "node:child_process" {
  export function execFileSync(
    file: string,
    args: string[],
    options: {
      cwd?: string;
      encoding: "utf8";
      input?: string;
      stdio?: ["ignore", "pipe", "inherit"];
    },
  ): string;
}

declare module "node:fs/promises" {
  export function readFile(path: string, encoding: "utf8"): Promise<string>;
  export function writeFile(
    path: string,
    data: string | Uint8Array,
  ): Promise<void>;
  export function mkdtemp(prefix: string): Promise<string>;
  export function rm(
    path: string,
    options: { force: true; recursive?: true },
  ): Promise<void>;
}

declare module "node:os" {
  export function tmpdir(): string;
}

declare module "node:path" {
  export function join(...parts: string[]): string;
}
