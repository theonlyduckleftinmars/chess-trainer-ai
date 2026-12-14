const BASE = "http://return.invalid";
const CALLBACK_PATHS = ["/auth/callback", "/settings/lichess"];
const GAME_PATH =
  /^\/(?:games|bot-games)\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

function isRoute(pathname: string, routePaths: readonly string[]) {
  return (
    GAME_PATH.test(pathname) ||
    (!pathname.includes("$") && routePaths.includes(pathname))
  );
}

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
  if (
    !url ||
    url.origin !== BASE ||
    CALLBACK_PATHS.includes(url.pathname) ||
    !isRoute(url.pathname, routePaths)
  ) {
    return undefined;
  }
  return url.pathname + url.search + url.hash;
}
