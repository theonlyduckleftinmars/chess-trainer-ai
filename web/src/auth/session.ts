import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import type { QueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { z } from "zod";
import { auth, storageKey } from "./client";
import { errorCodeOf } from "./errorCode";

// id is a string when signed in, null when signed out and undefined while another tab's change cannot be read here yet.
type Shown = { id: string | null | undefined; email?: string };

const CHANGE_WAIT_MS = 2000;
const nobody: Shown = { id: null };
const changing: Shown = { id: undefined };
let shown = nobody;
let announced: string | null = null;
let waiting: ReturnType<typeof setTimeout> | undefined;
let cache: QueryClient | undefined;
const listeners = new Set<() => void>();

const storedSession = z.object({
  user: z.object({
    id: z.string(),
    email: z.string().optional().catch(undefined),
  }),
});

// localStorage decides who this tab shows: auth-js writes it before it announces a change, and the browser sends a storage event once another tab's write can be read here.
function storedUser(): Shown {
  try {
    const stored = JSON.parse(localStorage.getItem(storageKey) ?? "");
    return storedSession.safeParse(stored).data?.user ?? nobody;
  } catch {
    return nobody;
  }
}

function show(next: Shown) {
  clearTimeout(waiting);
  // every message restarts this wait and the timer reads storage only when it ends, so it never shows a user that a newer message replaced
  if (next.id === undefined) {
    waiting = setTimeout(() => show(storedUser()), CHANGE_WAIT_MS);
  }
  if (next.id === shown.id) return;
  shown = next;
  cache?.clear();
  for (const listener of listeners) listener();
}

function onAuthEvent(event: AuthChangeEvent, session: Session | null) {
  const stored = storedUser();
  const said = session?.user.id ?? null;
  if (event === "INITIAL_SESSION" || stored.id === said) {
    show(stored);
  } else {
    announced = said;
    show(changing);
  }
}

function onStorage(event: StorageEvent) {
  if (event.key !== storageKey && event.key !== null) return;
  const stored = storedUser();
  if (shown.id !== undefined || stored.id === announced) show(stored);
}

export function adoptStoredUser() {
  if (shown.id !== undefined) show(storedUser());
}

export function watchSession(queryClient: QueryClient) {
  cache = queryClient;
  window.addEventListener("storage", onStorage);
  return new Promise<void>((known) => {
    auth.onAuthStateChange((event, session) => {
      onAuthEvent(event, session);
      known();
    });
  });
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function currentUserId() {
  return shown.id;
}

export function isSignedIn() {
  return shown.id !== null;
}

export function useUserId() {
  return useSyncExternalStore(subscribe, currentUserId);
}

export function useUserEmail() {
  return useSyncExternalStore(subscribe, () => shown.email);
}

function whenSignedOut() {
  return new Promise<void>((resolve) => {
    const check = () => {
      if (shown.id === null) {
        listeners.delete(check);
        resolve();
      }
    };
    listeners.add(check);
    check();
  });
}

export async function signOutHere() {
  await Promise.race([
    whenSignedOut(),
    errorCodeOf(auth.signOut({ scope: "local" })),
  ]);
  return shown.id === null;
}
