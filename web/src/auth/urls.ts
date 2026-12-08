const BASE = "http://return.invalid";

function parse(value: string) {
  try {
    return new URL(value, BASE);
  } catch {
    return null;
  }
}

export function safeReturnAddress(
  value: string | undefined,
  routePaths: readonly string[],
) {
  if (value === undefined || !/^\/(?![/\\])/.test(value)) return undefined;
  if (value.includes("\\")) return undefined;
  const url = parse(value);
  if (!url || url.origin !== BASE || !routePaths.includes(url.pathname)) {
    return undefined;
  }
  return url.pathname + url.search + url.hash;
}
