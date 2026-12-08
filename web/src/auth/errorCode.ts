import {
  isAuthRetryableFetchError,
  isAuthSessionMissingError,
} from "@supabase/auth-js";

export const UNREACHABLE = "unreachable";
const TOO_MANY_TRIES = "over_request_rate_limit";

export async function errorCodeOf(
  request: PromiseLike<{
    error: { code?: string; status?: number } | null;
  }>,
) {
  try {
    const { error } = await request;
    if (!error) return null;
    if (isAuthSessionMissingError(error)) return "session_not_found";
    if (isAuthRetryableFetchError(error)) return UNREACHABLE;
    return error.code ?? (error.status === 429 ? TOO_MANY_TRIES : "");
  } catch {
    return "";
  }
}

const COUNTS_AS_SENT = [
  "over_email_send_rate_limit",
  "user_already_exists",
] as const;

export function emailSent(
  code: string | null,
): code is null | (typeof COUNTS_AS_SENT)[number] {
  return code === null || (COUNTS_AS_SENT as readonly string[]).includes(code);
}

const SESSION_EXPIRED = [
  "reauthentication_needed",
  "current_password_required",
  "session_not_found",
];

export function sessionExpired(code: string) {
  return SESSION_EXPIRED.includes(code);
}
