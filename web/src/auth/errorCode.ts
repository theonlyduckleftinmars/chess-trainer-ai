export async function errorCodeOf(
  request: PromiseLike<{ error: { code?: string } | null }>,
) {
  try {
    const { error } = await request;
    return error ? (error.code ?? "") : null;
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
