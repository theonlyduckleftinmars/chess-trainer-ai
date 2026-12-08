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

const RATE_LIMITED = "over_email_send_rate_limit";

export function emailSent(
  code: string | null,
): code is null | typeof RATE_LIMITED {
  return code === null || code === RATE_LIMITED;
}
