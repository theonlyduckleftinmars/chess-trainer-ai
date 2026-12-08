import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { AuthApiError, AuthRetryableFetchError } from "@supabase/auth-js";
import type { Session } from "@supabase/auth-js";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { auth } from "@/auth/client";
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

export function refusal(code: string, status = 400) {
  return new AuthApiError("Supabase says something", status, code);
}

export function networkFailure() {
  return new AuthRetryableFetchError("Failed to fetch", 0);
}

export function withSession(current: Session | null) {
  vi.mocked(auth.getSession).mockResolvedValue(
    current
      ? { data: { session: current }, error: null }
      : { data: { session: null }, error: null },
  );
}

export function mountRouter() {
  const router = createAppRouter();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

export async function renderAt(path: string, current: Session | null = null) {
  withSession(current);
  window.history.pushState(null, "", path);
  const router = mountRouter();
  await waitFor(() => {
    if (screen.queryAllByRole("heading", { level: 1 }).length === 0) {
      throw new Error("page has not rendered");
    }
  });
  return router;
}

export function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

export function click(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
}
