import type { QueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { auth } from "./client";
import { errorCodeOf } from "./errorCode";

let userId: string | null = null;
let cache: QueryClient | undefined;
const listeners = new Set<() => void>();

export function adoptUser(next: string | null) {
  if (next === userId) return;
  userId = next;
  cache?.clear();
  for (const listener of listeners) listener();
}

export function watchSession(queryClient: QueryClient) {
  cache = queryClient;
  return new Promise<void>((known) => {
    auth.onAuthStateChange((_event, session) => {
      adoptUser(session?.user.id ?? null);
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
