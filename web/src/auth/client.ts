import { GoTrueClient } from "@supabase/auth-js";
import { env } from "@/env";

export const storageKey = "supabase.auth.token";

const shared = {
  url: new URL("/auth/v1", env.VITE_SUPABASE_URL).href,
  headers: { apikey: env.VITE_SUPABASE_PUBLISHABLE_KEY },
  detectSessionInUrl: false,
};

export const auth = new GoTrueClient({
  ...shared,
  storageKey,
  flowType: "pkce",
});

export const confirmationAuth = new GoTrueClient({
  ...shared,
  storageKey: "supabase.auth.confirmation",
  persistSession: false,
  autoRefreshToken: false,
});
