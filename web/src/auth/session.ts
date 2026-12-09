import type { Session } from "@supabase/auth-js";
import type { QueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { auth, storageKey } from "./client";
import { errorCodeOf } from "./errorCode";

let userId: string | null = null;
let userEmail: string | undefined;
let cache: QueryClient | undefined;
const listeners = new Set<() => void>();
const waiting = new Set<() => void>();
// Users this tab left because of an event whose session may not be readable here yet: a read that still shows one is late, not news.
const left = new Set<string | null>();

function adoptUser(next: string | null, email?: string) {
  if (next === userId) return;
  userId = next;
  userEmail = email;
  cache?.clear();
  for (const listener of listeners) listener();
  wakeReaders();
}

function wakeReaders() {
  const readers = [...waiting];
  waiting.clear();
  for (const resume of readers) resume();
}

async function readStorage() {
  const { data, error } = await auth.getSession();
  const stored = data.session?.user.id ?? null;
  if (stored === userId) left.clear();
  else if (!left.has(stored) && !error) {
    adoptUser(stored, data.session?.user.email);
  }
  return data.session;
}

export async function storedSessionOf(id: string): Promise<Session | null> {
  for (;;) {
    const stored = await readStorage();
    if (userId !== id) return null;
    if (stored?.user.id === id) return stored;
    if (!left.has(stored?.user.id ?? null)) return null;
    await new Promise<void>((resume) => waiting.add(resume));
  }
}

function onStorage(event: StorageEvent) {
  if (event.key === storageKey) void readStorage().then(wakeReaders);
}

export function watchSession(queryClient: QueryClient) {
  cache = queryClient;
  window.addEventListener("storage", onStorage);
  return new Promise<void>((known) => {
    auth.onAuthStateChange((event, session) => {
      const next = session?.user.id ?? null;
      if (next !== userId && event !== "INITIAL_SESSION") left.add(userId);
      adoptUser(next, session?.user.email);
      known();
    });
  });
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function currentUserId() {
  return userId;
}

export function isSignedIn() {
  return userId !== null;
}

export function useUserId() {
  return useSyncExternalStore(subscribe, currentUserId);
}

export function useUserEmail() {
  return useSyncExternalStore(subscribe, () => userEmail);
}

function whenSignedOut() {
  return new Promise<void>((resolve) => {
    const check = () => {
      if (userId === null) {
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
  return userId === null;
}
