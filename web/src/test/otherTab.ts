import { GoTrueClient } from "@supabase/auth-js";

export function otherTab() {
  const waiting: (() => void)[] = [];
  function visibleLater(key: string, value: string | null) {
    waiting.push(() => {
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, value);
      window.dispatchEvent(
        new StorageEvent("storage", {
          key,
          newValue: value,
          storageArea: localStorage,
        }),
      );
    });
  }
  const client = new GoTrueClient({
    url: "http://localhost:54321/auth/v1",
    headers: { apikey: "test-publishable-key" },
    detectSessionInUrl: false,
    flowType: "pkce",
    storage: {
      getItem: (key) => localStorage.getItem(key),
      setItem: (key, value) => visibleLater(key, value),
      removeItem: (key) => visibleLater(key, null),
    },
  });
  return {
    client,
    storageCatchesUp: (writes = waiting.length) =>
      waiting.splice(0, writes).forEach((write) => write()),
  };
}
