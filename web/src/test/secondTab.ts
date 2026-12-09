import { GoTrueClient } from "@supabase/auth-js";

export async function secondTab() {
  const tab = new GoTrueClient({
    url: "http://localhost:54321/auth/v1",
    headers: { apikey: "test-publishable-key" },
    detectSessionInUrl: false,
    flowType: "pkce",
  });
  await tab.getSession();
  return tab;
}
