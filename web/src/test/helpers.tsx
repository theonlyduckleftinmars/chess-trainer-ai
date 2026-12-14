import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { AuthApiError, AuthRetryableFetchError } from "@supabase/auth-js";
import type { AuthChangeEvent, Session } from "@supabase/auth-js";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { act, StrictMode } from "react";
import { vi } from "vitest";
import { auth, storageKey } from "@/auth/client";
import { watchSession } from "@/auth/session";
import { dayNumber, newProgress, type Progress } from "@/boardVision/mastery";
import { PROGRESS_KEY } from "@/boardVision/useBoardVisionProgress";
import { MotionProvider } from "@/lib/MotionProvider";
import { createQueryClient } from "@/lib/queryClient";
import { createAppRouter } from "@/router";

export const session: Session = {
  access_token: "access",
  refresh_token: "refresh",
  expires_in: 900,
  token_type: "bearer",
  user: {
    id: "user-1",
    aud: "authenticated",
    app_metadata: {},
    user_metadata: {},
    created_at: "2026-12-08T00:00:00Z",
    email: "owner@example.com",
  },
};

export const otherSession: Session = {
  ...session,
  access_token: "other-access",
  user: { ...session.user, id: "user-2", email: "other@example.com" },
};

export const thirdSession: Session = {
  ...session,
  access_token: "third-access",
  user: { ...session.user, id: "user-3", email: "third@example.com" },
};

export function refusal(code: string, status = 400) {
  return new AuthApiError("Supabase says something", status, code);
}

export function networkFailure() {
  return new AuthRetryableFetchError("Failed to fetch", 0);
}

type Listener = (event: AuthChangeEvent, session: Session | null) => void;

const listeners = new Set<Listener>();
let latest: Session | null = null;
let client = createQueryClient();

export function getQueryClient() {
  return client;
}

export function storeSession(current: Session | null) {
  if (current) localStorage.setItem(storageKey, JSON.stringify(current));
  else localStorage.removeItem(storageKey);
}

export function emitAuth(event: AuthChangeEvent, current: Session | null) {
  latest = current;
  storeSession(current);
  act(() => {
    for (const listener of listeners) listener(event, current);
  });
}

export function withSession(current: Session | null) {
  vi.mocked(auth.getSession).mockResolvedValue({
    data: { session: current },
    error: null,
  } as never);
  emitAuth(current ? "SIGNED_IN" : "SIGNED_OUT", current);
}

export function mountRouter(strict = false) {
  const router = createAppRouter(client);
  const app = (
    <MotionProvider>
      <QueryClientProvider client={client}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </MotionProvider>
  );
  render(strict ? <StrictMode>{app}</StrictMode> : app);
  return router;
}

export async function renderAt(
  path: string,
  current: Session | null = null,
  progress?: Progress | null,
  strict = false,
) {
  listeners.clear();
  latest = current;
  storeSession(current);
  vi.mocked(auth.onAuthStateChange).mockImplementation((callback) => {
    listeners.add(callback as Listener);
    void callback("INITIAL_SESSION", latest);
    return { data: { subscription: { unsubscribe: vi.fn() } } } as never;
  });
  vi.mocked(auth.getSession).mockResolvedValue({
    data: { session: current },
    error: null,
  } as never);
  vi.mocked(auth.refreshSession).mockResolvedValue({
    data: { user: null, session: null },
    error: refusal("refresh_token_not_found"),
  });
  client = createQueryClient();
  await watchSession(client);
  if (current && progress !== null) {
    client.setQueryData(
      PROGRESS_KEY,
      progress ?? newProgress(dayNumber(new Date())),
    );
  }
  window.history.pushState(null, "", path);
  const router = mountRouter(strict);
  await waitFor(() => {
    if (screen.queryAllByRole("heading", { level: 1 }).length === 0) {
      throw new Error("page has not rendered");
    }
  });
  return router;
}

export function mainNav(layout: "wide" | "phone") {
  const banner = screen.getByRole("banner");
  const nav = screen
    .getAllByRole("navigation", { name: "Main" })
    .find((candidate) => banner.contains(candidate) === (layout === "wide"));
  if (!nav) throw new Error(`no ${layout} main navigation`);
  return nav;
}

export function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

export function click(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
}

export function clickLink(name: string | RegExp) {
  fireEvent.click(screen.getByRole("link", { name }));
}
