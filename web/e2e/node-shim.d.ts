// @types/node is not a dependency, so this declares only what the stack flows use.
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
