import { GoTrueClient } from "@supabase/auth-js";
import { env } from "@/env";

export const auth = new GoTrueClient({
  url: new URL("/auth/v1", env.VITE_SUPABASE_URL).href,
  headers: { apikey: env.VITE_SUPABASE_PUBLISHABLE_KEY },
  flowType: "pkce",
  detectSessionInUrl: false,
});
