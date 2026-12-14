import type { QueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { ApiError } from "@/lib/api";
import {
  accountsQuery,
  finishLichessVerify,
  goalsQuery,
  needsVerifying,
} from "@/lib/endpoints";

export const LICHESS_RETURN_PATH = "/settings/lichess";
export const LICHESS_STATE_INVALID = "lichess_state_invalid";
export const VERIFIED = "ok";

const schema = z.object({
  code: z.string().regex(/^[A-Za-z0-9_-]{1,256}$/),
  state: z.string().regex(/^[A-Za-z0-9_-]{43}$/),
});

export type LichessReturn = z.infer<typeof schema>;

export type LichessResult = { code: string; requestId?: string };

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

const finishes = new Map<string, Promise<LichessResult>>();

export function finishOnce(returned: LichessReturn | null, owner: string) {
  if (returned === null)
    return Promise.resolve({ code: LICHESS_STATE_INVALID });
  const key = `${owner} ${returned.state}`;
  let finish = finishes.get(key);
  if (!finish) {
    finish = finishLichessVerify(returned.code, returned.state, owner).then(
      (): LichessResult => ({ code: VERIFIED }),
      (error: unknown): LichessResult =>
        error instanceof ApiError
          ? { code: error.code, requestId: error.requestId }
          : { code: "internal_error" },
    );
    finishes.set(key, finish);
  }
  return finish;
}

async function lichessVerifiedNow(queryClient: QueryClient) {
  try {
    const accounts = await queryClient.fetchQuery({
      ...accountsQuery,
      staleTime: 0,
    });
    return accounts.some(
      (account) => account.site === "lichess" && !needsVerifying(account),
    );
  } catch {
    return false;
  }
}

export async function settleReturn(
  returned: LichessReturn | null,
  owner: string,
  queryClient: QueryClient,
): Promise<LichessResult> {
  const result = await finishOnce(returned, owner);
  if (result.code === VERIFIED) {
    await queryClient.refetchQueries({ queryKey: accountsQuery.queryKey });
    return result;
  }
  if (
    result.code === LICHESS_STATE_INVALID &&
    (await lichessVerifiedNow(queryClient))
  ) {
    return { code: VERIFIED };
  }
  return result;
}

export async function onboardingUnfinished(queryClient: QueryClient) {
  try {
    const goals = await queryClient.fetchQuery({ ...goalsQuery, staleTime: 0 });
    return goals.length === 0;
  } catch {
    return false;
  }
}
