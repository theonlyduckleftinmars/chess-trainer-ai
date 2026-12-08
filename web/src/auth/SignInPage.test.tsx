import { screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import {
  click,
  networkFailure,
  refusal,
  renderAt,
  session,
  type,
} from "@/test/helpers";
import { auth } from "./client";
import { generalMessage, messageFor } from "./messages";

function refusedWith(error: Error) {
  return { data: { user: null, session: null }, error } as never;
}

async function submit(email = "a@example.com") {
  type("Email", email);
  type("Password", "some password");
  click("Sign in");
}

test("shows field errors tied to their fields and sends nothing", async () => {
  await renderAt("/sign-in");
  type("Email", "nope");
  click("Sign in");

  await screen.findByText("Enter a valid email address.");
  expect(screen.getByLabelText("Email").getAttribute("aria-invalid")).toBe(
    "true",
  );
  expect(screen.getByLabelText("Password").getAttribute("aria-invalid")).toBe(
    "true",
  );
  expect(screen.getByText("Enter your password.")).toBeDefined();
  expect(auth.signInWithPassword).not.toHaveBeenCalled();
});

test("sends the credentials and lands on /games", async () => {
  vi.mocked(auth.signInWithPassword).mockImplementation(async () => {
    vi.mocked(auth.getSession).mockResolvedValue({
      data: { session },
      error: null,
    });
    return { data: { user: session.user, session }, error: null };
  });
  const router = await renderAt("/sign-in");

  await submit();

  await screen.findByRole("heading", { name: "Your games" });
  expect(auth.signInWithPassword).toHaveBeenCalledWith({
    email: "a@example.com",
    password: "some password",
  });
  expect(router.state.location.pathname).toBe("/games");
});

test("a wrong email and a wrong password get the same message", async () => {
  vi.mocked(auth.signInWithPassword).mockResolvedValue(
    refusedWith(refusal("invalid_credentials")),
  );
  await renderAt("/sign-in");

  await submit("nobody@example.com");
  const unknownEmail = (await screen.findByRole("alert")).textContent;
  await submit("known@example.com");
  const wrongPassword = (await screen.findByRole("alert")).textContent;

  expect(unknownEmail).toBe(messageFor("invalid_credentials"));
  expect(wrongPassword).toBe(unknownEmail);
  expect(document.body.textContent).not.toContain("Supabase says");
});

test("an unconfirmed email can ask for the link again", async () => {
  vi.mocked(auth.signInWithPassword).mockResolvedValue(
    refusedWith(refusal("email_not_confirmed")),
  );
  vi.mocked(auth.resend).mockResolvedValue({
    data: { user: null, session: null },
    error: null,
  });
  await renderAt("/sign-in");

  await submit("later@example.com");

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Confirm your email first.",
  );
  click("Send it again");
  await screen.findByText("We sent it again. Check your email.");
  expect(auth.resend).toHaveBeenCalledWith({
    type: "signup",
    email: "later@example.com",
  });
});

test("the resend button goes away when the next attempt is refused for another reason", async () => {
  vi.mocked(auth.signInWithPassword)
    .mockResolvedValueOnce(refusedWith(refusal("email_not_confirmed")))
    .mockResolvedValueOnce(refusedWith(refusal("invalid_credentials")));
  await renderAt("/sign-in");

  await submit();
  await screen.findByRole("button", { name: "Send it again" });
  click("Sign in");

  await screen.findByText(messageFor("invalid_credentials"));
  expect(screen.queryByRole("button", { name: "Send it again" })).toBeNull();
});

test.each([
  ["over_request_rate_limit", messageFor("over_request_rate_limit")],
  ["something_new", generalMessage],
])("a refusal with code %s shows our own message", async (code, message) => {
  vi.mocked(auth.signInWithPassword).mockResolvedValue(
    refusedWith(refusal(code)),
  );
  await renderAt("/sign-in");

  await submit();

  expect((await screen.findByRole("alert")).textContent).toBe(message);
});

test("a network failure shows the general message and keeps the form", async () => {
  vi.mocked(auth.signInWithPassword).mockResolvedValue(
    refusedWith(networkFailure()),
  );
  await renderAt("/sign-in");

  await submit();

  expect((await screen.findByRole("alert")).textContent).toBe(generalMessage);
  expect(screen.getByRole("button", { name: "Sign in" })).toBeDefined();
});

test("links to the other account pages", async () => {
  await renderAt("/sign-in");

  expect(
    screen
      .getByRole("link", { name: "Forgot your password?" })
      .getAttribute("href"),
  ).toBe("/forgot-password");
  expect(
    screen
      .getByRole("link", { name: "Create an account" })
      .getAttribute("href"),
  ).toBe("/sign-up");
});
