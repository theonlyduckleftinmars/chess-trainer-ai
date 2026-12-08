import { z } from "zod";

const schema = z.object({
  type: z.enum(["signup", "recovery"]),
  token_hash: z.string().min(1).max(256),
});

export type EmailLink = z.infer<typeof schema>;

export function takeEmailLink(hash: string): EmailLink | null {
  window.history.replaceState(
    window.history.state,
    "",
    window.location.pathname + window.location.search,
  );
  const parsed = schema.safeParse(
    Object.fromEntries(new URLSearchParams(hash)),
  );
  return parsed.success ? parsed.data : null;
}
