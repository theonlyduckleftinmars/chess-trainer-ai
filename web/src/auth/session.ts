import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import type { QueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { z } from "zod";
import { auth, storageKey } from "./client";
import { errorCodeOf } from "./errorCode";

// string: signed in. null: signed out. undefined: another tab changed the user and this tab cannot read it yet.
let userId: string | null | undefined = null;
let userEmail: string | undefined;
let announced: string | null = null;
let cache: QueryClient | undefined;
const listeners = new Set<() => void>();

const storedSession = z.object({
  user: z.object({
    id: z.string(),
    email: z.string().optional().catch(undefined),
  }),
});

// localStorage decides who this tab shows: auth-js writes it before it announces a change, and the browser sends a storage event once another tab's write can be read here.
function storedUser() {
  try {
    const stored = JSON.parse(localStorage.getItem(storageKey) ?? "");
    const parsed = storedSession.safeParse(stored);
    return parsed.success ? parsed.data.user : null;
  } catch {
    return null;
  }
}

function show(next: string | null | undefined, email?: string) {
  if (next === userId) return;
  userId = next;
  userEmail = email;
  cache?.clear();
  for (const listener of listeners) listener();
}

function adopt(user: ReturnType<typeof storedUser>) {
  show(user?.id ?? null, user?.email);
}

function onAuthEvent(event: AuthChangeEvent, session: Session | null) {
  const user = storedUser();
  const said = session?.user.id ?? null;
  if (event === "INITIAL_SESSION" || (user?.id ?? null) === said) {
    adopt(user);
  } else {
    announced = said;
    show(undefined);
  }
}

function onStorage(event: StorageEvent) {
  if (event.key !== storageKey && event.key !== null) return;
  const user = storedUser();
  if (userId !== undefined || (user?.id ?? null) === announced) adopt(user);
}

export function adoptStoredUser() {
  if (userId !== undefined) adopt(storedUser());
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
