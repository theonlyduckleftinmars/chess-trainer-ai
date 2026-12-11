import { z } from "zod";
import { ApiError } from "@/lib/api";
import { finishLichessVerify } from "@/lib/endpoints";

export const LICHESS_RETURN_PATH = "/settings/lichess";
export const LICHESS_STATE_INVALID = "lichess_state_invalid";
export const VERIFIED = "ok";

const schema = z.object({
  code: z.string().regex(/^[A-Za-z0-9_-]{1,256}$/),
  state: z.string().regex(/^[A-Za-z0-9_-]{43}$/),
});

export type LichessReturn = z.infer<typeof schema>;

export function takeLichessReturn(query: string): LichessReturn | null {
  window.history.replaceState(
    window.history.state,
    "",
    window.location.pathname,
  );
  const parsed = schema.safeParse(
    Object.fromEntries(new URLSearchParams(query)),
  );
  return parsed.success ? parsed.data : null;
}

export function signInReturnAddress(location: {
  pathname: string;
  href: string;
}) {
  return location.pathname === LICHESS_RETURN_PATH
    ? "/settings"
    : location.href;
}

const finishes = new Map<string, Promise<string>>();

export function finishOnce(returned: LichessReturn | null, owner: string) {
  if (returned === null) return Promise.resolve(LICHESS_STATE_INVALID);
  const key = `${owner} ${returned.state}`;
  let finish = finishes.get(key);
  if (!finish) {
    finish = finishLichessVerify(returned.code, returned.state, owner).then(
      () => VERIFIED,
      (error: unknown) =>
        error instanceof ApiError ? error.code : "internal_error",
    );
    finishes.set(key, finish);
  }
  return finish;
}
