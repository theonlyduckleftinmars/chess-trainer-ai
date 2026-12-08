import { screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { click, networkFailure, refusal, renderAt, type } from "@/test/helpers";
import { auth } from "./client";
import { generalMessage, messageFor } from "./messages";

const sent = { data: { user: null, session: null }, error: null };

function refusedWith(error: Error & { code?: string }) {
  return { data: { user: null, session: null }, error } as never;
}

async function fillAndSubmit(
  email = "new@example.com",
  password = "correct horse battery",
) {
  await renderAt("/sign-up");
  type("Email", email);
  type("Password", password);
  click("Create account");
}

test("says how long the password must be before submitting", async () => {
  await renderAt("/sign-up");

  const hint = screen.getByText("At least 12 characters.");
  expect(
    screen.getByLabelText("Password").getAttribute("aria-describedby"),
  ).toBe(hint.id);
});

test("shows field errors tied to their fields and sends nothing", async () => {
  await renderAt("/sign-up");
  type("Email", "not an email");
  type("Password", "short");
  click("Create account");

  const email = screen.getByLabelText("Email");
  const password = screen.getByLabelText("Password");
  await screen.findByText("Enter a valid email address.");
  expect(email.getAttribute("aria-invalid")).toBe("true");
  expect(
    document.getElementById(email.getAttribute("aria-describedby")!)
      ?.textContent,
  ).toBe("Enter a valid email address.");
  expect(password.getAttribute("aria-describedby")).toContain(
    screen.getByText("At least 12 characters.").id,
  );
  expect(screen.getByText("Use at least 12 characters.")).toBeDefined();
  expect(auth.signUp).not.toHaveBeenCalled();
});

test.each([
  ["72 ASCII characters", "a".repeat(72), true],
  ["73 ASCII characters", "a".repeat(73), false],
  ["36 two-byte characters, 72 bytes", "\u00e9".repeat(36), true],
  ["37 two-byte characters, 74 bytes", "\u00e9".repeat(37), false],
  ["18 four-byte characters, 72 bytes", "\u{1F600}".repeat(18), true],
  ["19 four-byte characters, 76 bytes", "\u{1F600}".repeat(19), false],
])("a password of %s", async (_name, password, accepted) => {
  vi.mocked(auth.signUp).mockResolvedValue(sent);

  await fillAndSubmit("new@example.com", password);

  if (accepted) {
    await screen.findByRole("heading", { name: "Check your email" });
    expect(auth.signUp).toHaveBeenCalledWith({
      email: "new@example.com",
      password,
    });
  } else {
    const field = screen.getByLabelText("Password");
    await waitFor(() =>
      expect(field.getAttribute("aria-invalid")).toBe("true"),
    );
    expect(screen.getByText(/at most 72 characters/)).toBeDefined();
    expect(auth.signUp).not.toHaveBeenCalled();
  }
});

test("sends the email and password only, and says to check email", async () => {
  vi.mocked(auth.signUp).mockResolvedValue(sent);

  await fillAndSubmit();

  await screen.findByRole("heading", { name: "Check your email" });
  expect(auth.signUp).toHaveBeenCalledWith({
    email: "new@example.com",
    password: "correct horse battery",
  });
  expect(document.body.textContent).not.toContain("new@example.com");
  const main = within(screen.getByRole("main"));
  expect(main.getByRole("link", { name: "Sign in" })).toBeDefined();
  expect(main.getByRole("link", { name: "reset your password" })).toBeDefined();
});

test("a new, an existing and a rate-limited address all see the same page", async () => {
  const pages: (string | null)[] = [];
  for (const result of [
    sent,
    refusedWith(refusal("user_already_exists")),
    refusedWith(refusal("over_email_send_rate_limit")),
  ]) {
    vi.mocked(auth.signUp).mockResolvedValue(result);
    await fillAndSubmit(`person${pages.length}@example.com`);
    await screen.findByRole("heading", { name: "Check your email" });
    pages.push(document.querySelector("main")!.textContent);
    document.body.innerHTML = "";
  }

  expect(new Set(pages).size).toBe(1);
});

test("a weak password is refused with a message on the password field", async () => {
  vi.mocked(auth.signUp).mockResolvedValue(
    refusedWith(refusal("weak_password")),
  );

  await fillAndSubmit();

  const password = screen.getByLabelText("Password");
  await waitFor(() =>
    expect(password.getAttribute("aria-invalid")).toBe("true"),
  );
  expect(screen.getByText(messageFor("weak_password"))).toBeDefined();
  expect(document.activeElement).toBe(password);
  expect(document.body.textContent).not.toContain("Supabase says");
});

test("an address Supabase will not accept is refused on the email field", async () => {
  vi.mocked(auth.signUp).mockResolvedValue(
    refusedWith(refusal("email_address_invalid")),
  );

  await fillAndSubmit();

  await screen.findByText(messageFor("email_address_invalid"));
  expect(screen.getByLabelText("Email").getAttribute("aria-invalid")).toBe(
    "true",
  );
});

test.each([
  ["signup_disabled", messageFor("signup_disabled")],
  ["over_request_rate_limit", messageFor("over_request_rate_limit")],
  ["something_new", generalMessage],
])("a refusal with code %s shows our own message", async (code, message) => {
  vi.mocked(auth.signUp).mockResolvedValue(refusedWith(refusal(code)));

  await fillAndSubmit();

  expect((await screen.findByRole("alert")).textContent).toBe(message);
  expect(document.body.textContent).not.toContain("Supabase says");
});

test("a network failure shows the general message and keeps the form", async () => {
  vi.mocked(auth.signUp).mockResolvedValue(refusedWith(networkFailure()));

  await fillAndSubmit();

  expect((await screen.findByRole("alert")).textContent).toBe(generalMessage);
  expect(screen.getByRole("button", { name: "Create account" })).toBeDefined();
});

test("a request that throws shows the general message", async () => {
  vi.mocked(auth.signUp).mockRejectedValue(new TypeError("Failed to fetch"));

  await fillAndSubmit();

  expect((await screen.findByRole("alert")).textContent).toBe(generalMessage);
});

test("Send it again starts out waiting for a minute", async () => {
  vi.mocked(auth.signUp).mockResolvedValue(sent);

  await fillAndSubmit();

  await screen.findByRole("heading", { name: "Check your email" });
  const resend = screen.getByRole("button", { name: "Send it again" });
  expect((resend as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByText(/in 60 seconds/)).toBeDefined();
});
