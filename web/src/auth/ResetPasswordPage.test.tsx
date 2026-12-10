import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { AuthSessionMissingError } from "@supabase/auth-js";
import { expect, test, vi } from "vitest";
import {
  click,
  mountRouter,
  networkFailure,
  refusal,
  renderAt,
  session,
  type,
} from "@/test/helpers";
import { auth } from "./client";
import { generalMessage, messageFor, passwordChanged } from "./messages";
import { APP_NAME } from "@/lib/appName";

const password = "correct horse battery";

function updateReturns(error: Error | null) {
  vi.mocked(auth.updateUser).mockResolvedValue({
    data: error ? { user: null } : { user: session.user },
    error,
  } as never);
}

async function submit(value = password) {
  const router = await renderAt("/reset-password", session);
  type("New password", value);
  click("Save new password");
  return router;
}

test("a signed-out visitor is sent to forgot-password", async () => {
  const router = await renderAt("/reset-password");

  expect(router.state.location.pathname).toBe("/forgot-password");
  expect(
    screen.getByRole("heading", { name: "Forgot your password?" }),
  ).toBeDefined();
});

test("shows the account's email address and one password field", async () => {
  await renderAt("/reset-password", session);

  expect(
    screen.getByRole("heading", { level: 1, name: "Choose a new password" }),
  ).toBeDefined();
  expect(screen.getByText("owner@example.com").tagName).toBe("STRONG");
  expect(screen.getAllByLabelText(/password/i)).toHaveLength(1);
  expect(document.title).toBe(`Choose a new password | ${APP_NAME}`);
});

test("the show button reveals and hides the password", async () => {
  await renderAt("/reset-password", session);
  const field = screen.getByLabelText("New password") as HTMLInputElement;
  const show = screen.getByRole("button", { name: "Show password" });

  expect(field.type).toBe("password");
  expect(show.getAttribute("aria-pressed")).toBe("false");
  type("New password", password);
  fireEvent.click(show);

  expect(field.type).toBe("text");
  expect(field.value).toBe(password);
  expect(show.getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(show);
  expect(field.type).toBe("password");
});

test("saves the password, stays signed in and says so on /games", async () => {
  updateReturns(null);
  await submit();

  await screen.findByRole("heading", { name: "Your games" });
  expect(auth.updateUser).toHaveBeenCalledWith({ password });
  expect(screen.getByText(passwordChanged).getAttribute("role")).toBe("status");
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
  expect(window.location.href).toBe("http://localhost:3000/games");
  expect(auth.signOut).not.toHaveBeenCalled();
});

test("says the password changed once, not again after a reload", async () => {
  updateReturns(null);
  await submit();
  await screen.findByText(passwordChanged);
  cleanup();

  mountRouter();

  await screen.findByRole("heading", { name: "Your games" });
  expect(screen.queryByText(passwordChanged)).toBeNull();
  expect(window.location.href).toBe("http://localhost:3000/games");
});

test("says the password changed once, not again after going Back to /games", async () => {
  updateReturns(null);
  const router = await submit();
  await screen.findByText(passwordChanged);
  await router.navigate({ to: "/forgot-password" });
  await screen.findByRole("heading", { name: "Forgot your password?" });

  window.history.back();

  await screen.findByRole("heading", { name: "Your games" });
  expect(screen.queryByText(passwordChanged)).toBeNull();
});

test("/games does not say the password changed when it was not", async () => {
  await renderAt("/games", session);

  expect(screen.queryByText(passwordChanged)).toBeNull();
});

test.each([
  ["too short", "short"],
  ["over 72 bytes", "é".repeat(37)],
])("a password that is %s is refused before sending", async (_name, value) => {
  await submit(value);

  const field = screen.getByLabelText("New password");
  await waitFor(() => expect(field.getAttribute("aria-invalid")).toBe("true"));
  expect(auth.updateUser).not.toHaveBeenCalled();
});

test("the current password is refused next to the field", async () => {
  updateReturns(refusal("same_password"));
  await submit();

  await screen.findByText(
    "That's your current password. Choose a different one.",
  );
  expect(
    screen.getByLabelText("New password").getAttribute("aria-invalid"),
  ).toBe("true");
});

test("a weak password gets the sign-up message", async () => {
  updateReturns(refusal("weak_password"));
  await submit();

  await screen.findByText(messageFor("weak_password"));
  expect(
    screen.getByLabelText("New password").getAttribute("aria-invalid"),
  ).toBe("true");
});

test.each([
  ["reauthentication_needed", refusal("reauthentication_needed")],
  ["current_password_required", refusal("current_password_required")],
  ["no session", new AuthSessionMissingError()],
  ["a session that no longer exists", refusal("session_not_found", 403)],
])("%s says the link expired and offers a new one", async (_name, error) => {
  updateReturns(error);
  await submit();

  await screen.findByText("This link has expired.");
  expect(screen.queryByLabelText("New password")).toBeNull();
  expect(
    screen.getByRole("link", { name: "Send a new link" }).getAttribute("href"),
  ).toBe("/forgot-password");
  expect(document.body.textContent).not.toContain("Supabase says");
});

test("a signed-in user can open the form to ask for a new link", async () => {
  updateReturns(refusal("current_password_required"));
  const router = await submit();

  fireEvent.click(await screen.findByRole("link", { name: "Send a new link" }));

  await screen.findByRole("heading", { name: "Forgot your password?" });
  expect(router.state.location.pathname).toBe("/forgot-password");
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
});

test.each([
  [
    "no answer from Supabase",
    networkFailure(),
    "We couldn't reach the sign-in service.",
  ],
  [
    "too many tries",
    refusal("over_request_rate_limit", 429),
    "Too many tries. Wait a few minutes and try again.",
  ],
  ["any other error", refusal("unexpected_failure", 500), generalMessage],
])("%s keeps the form", async (_name, error, message) => {
  updateReturns(error);
  await submit();

  expect((await screen.findByRole("alert")).textContent).toBe(message);
  expect(
    screen.getByRole("button", { name: "Save new password" }),
  ).toBeDefined();
  expect(screen.getByLabelText("New password")).toBeDefined();
});
