const BASE = "http://return.invalid";

export function safeReturnAddress(
  value: string | undefined,
  routePaths: readonly string[],
) {
  if (value === undefined || !/^\/(?![/\\])/.test(value)) return undefined;
  if (value.includes("\\")) return undefined;
  const url = new URL(value, BASE);
  if (url.origin !== BASE || !routePaths.includes(url.pathname)) {
    return undefined;
  }
  return url.pathname + url.search + url.hash;
}
