import { isAuthRetryableFetchError, type Session } from "@supabase/auth-js";
import { z } from "zod";
import { auth } from "@/auth/client";
import { errorCodeOf } from "@/auth/errorCode";
import { adoptStoredUser, currentUserId } from "@/auth/session";
import { env } from "@/env";

export const NETWORK_ERROR = "network_error";
export const BAD_RESPONSE = "bad_response";
export const UNAUTHORIZED = "unauthorized";
const TIMEOUT_MS = 30_000;

export class ApiError extends Error {
  readonly code: string;
  readonly requestId: string | undefined;
  readonly status: number | undefined;

  constructor(code: string, requestId?: string, status?: number) {
    super(code);
    this.code = code;
    this.requestId = requestId;
    this.status = status;
  }
}

const failure = z.object({
  error: z.object({ code: z.string(), request_id: z.string() }),
});

type Method = "GET" | "PUT" | "POST" | "DELETE";

async function send(
  method: Method,
  path: string,
  body: unknown,
  token: string,
  signal: AbortSignal | undefined,
) {
  const timeout = AbortSignal.timeout(TIMEOUT_MS);
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  try {
    return await fetch(new URL(path, env.VITE_API_URL), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    });
  } catch {
    throw new ApiError(NETWORK_ERROR);
  }
}

async function read<T>(response: Response, envelope: z.ZodType<T>) {
  const json: unknown = await response.json().catch(() => undefined);
  if (response.ok) {
    const parsed = envelope.safeParse(json);
    if (parsed.success) return parsed.data;
    throw new ApiError(BAD_RESPONSE, undefined, response.status);
  }
  const parsed = failure.safeParse(json);
  if (parsed.success) {
    throw new ApiError(
      parsed.data.error.code,
      parsed.data.error.request_id,
      response.status,
    );
  }
  throw new ApiError(
    response.status === 401 ? UNAUTHORIZED : BAD_RESPONSE,
    undefined,
    response.status,
  );
}

function endSessionOf(userId: string) {
  adoptStoredUser();
  if (currentUserId() === userId) {
    void errorCodeOf(auth.signOut({ scope: "local" }));
  }
}

async function storedSession() {
  const { data, error } = await auth.getSession();
  if (isAuthRetryableFetchError(error)) throw new ApiError(NETWORK_ERROR);
  return data.session;
}

async function renewSession(stale: Session) {
  const stored = await storedSession();
  if (currentUserId() !== stale.user.id) return null;
  if (stored?.user.id !== stale.user.id) return null;
  if (stored.access_token !== stale.access_token) return stored;
  const { data, error } = await auth.refreshSession();
  if (isAuthRetryableFetchError(error)) throw new ApiError(NETWORK_ERROR);
  if (data.session) return data.session;
  const again = await storedSession();
  const rotated =
    again?.user.id === stale.user.id &&
    again.access_token !== stale.access_token;
  if (!rotated) endSessionOf(stale.user.id);
  return rotated ? again : null;
}

const renewals = new Map<string, Promise<Session | null>>();

function renew(stale: Session) {
  const userId = stale.user.id;
  let pending = renewals.get(userId);
  if (!pending) {
    pending = renewSession(stale).finally(() => renewals.delete(userId));
    renewals.set(userId, pending);
  }
  return pending;
}

async function sessionOf(asking: string) {
  const stored = await storedSession();
  if (stored?.user.id === asking && currentUserId() === asking) return stored;
  adoptStoredUser();
  throw new ApiError(UNAUTHORIZED);
}

export function assertShown(userId: string) {
  adoptStoredUser();
  if (currentUserId() !== userId) throw new ApiError(UNAUTHORIZED);
}

async function exchange<T>(
  method: Method,
  path: string,
  envelope: z.ZodType<T>,
  body?: unknown,
  asking = currentUserId(),
  signal?: AbortSignal,
) {
  if (!asking) throw new ApiError(UNAUTHORIZED);
  const session = await sessionOf(asking);

  let response = await send(method, path, body, session.access_token, signal);
  if (response.status === 401) {
    const renewed = await renew(session);
    if (renewed && currentUserId() === asking) {
      response = await send(method, path, body, renewed.access_token, signal);
      if (response.status === 401) endSessionOf(session.user.id);
    }
  }
  return read(response, envelope);
}

export async function request<T>(
  method: Method,
  path: string,
  schema: z.ZodType<T>,
  body?: unknown,
  asking = currentUserId(),
  signal?: AbortSignal,
) {
  const { data } = await exchange(
    method,
    path,
    z.object({ data: schema }),
    body,
    asking,
    signal,
  );
  return data;
}

const count = z.number().int().nonnegative();

const pageMeta = z.object({
  limit: z.number().int().positive(),
  page: z.number().int().positive(),
  total: count,
  reviewing: count,
});

export async function requestPage<T>(
  path: string,
  schema: z.ZodType<T>,
  asking = currentUserId(),
  signal?: AbortSignal,
) {
  const { data, meta } = await exchange(
    "GET",
    path,
    z.object({ data: schema, meta: pageMeta }),
    undefined,
    asking,
    signal,
  );
  return { data, meta };
}
