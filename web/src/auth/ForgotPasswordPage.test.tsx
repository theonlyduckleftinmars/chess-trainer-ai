import { screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { click, networkFailure, refusal, renderAt, type } from "@/test/helpers";
import { auth } from "./client";
import { forgotPasswordSent, generalMessage, messageFor } from "./messages";

function refusedWith(error: Error) {
  return { data: null, error } as never;
}

async function submit(email = "a@example.com") {
  await renderAt("/forgot-password");
  type("Email", email);
  click("Email me a link");
}

test("shows a field error tied to the field and sends nothing", async () => {
  await renderAt("/forgot-password");
  type("Email", "nope");
  click("Email me a link");

  await screen.findByText("Enter a valid email address.");
  expect(screen.getByLabelText("Email").getAttribute("aria-invalid")).toBe(
    "true",
  );
  expect(auth.resetPasswordForEmail).not.toHaveBeenCalled();
});

test("sends only the email address and says to check email", async () => {
  vi.mocked(auth.resetPasswordForEmail).mockResolvedValue({
    data: {},
    error: null,
  });

  await submit();

  await screen.findByText(forgotPasswordSent);
  expect(auth.resetPasswordForEmail).toHaveBeenCalledWith("a@example.com");
  expect(
    screen.getByRole("heading", { name: "Check your email" }),
  ).toBeDefined();
  expect(document.body.textContent).not.toContain("a@example.com");
  expect(
    screen.getByRole("link", { name: "Back to sign in" }).getAttribute("href"),
  ).toBe("/sign-in");
});

test("a known, an unknown and a rate-limited address all see the same page", async () => {
  const pages: (string | null)[] = [];
  for (const result of [
    { data: {}, error: null },
    { data: {}, error: null },
    refusedWith(refusal("over_email_send_rate_limit")),
  ]) {
    vi.mocked(auth.resetPasswordForEmail).mockResolvedValue(result);
    await submit(`person${pages.length}@example.com`);
    await screen.findByText(forgotPasswordSent);
    pages.push(document.querySelector("main")!.textContent);
    document.body.innerHTML = "";
  }

  expect(new Set(pages).size).toBe(1);
});

test.each([
  ["over_request_rate_limit", messageFor("over_request_rate_limit")],
  ["something_new", generalMessage],
])("a refusal with code %s shows our own message", async (code, message) => {
  vi.mocked(auth.resetPasswordForEmail).mockResolvedValue(
    refusedWith(refusal(code)),
  );

  await submit();

  expect((await screen.findByRole("alert")).textContent).toBe(message);
  expect(screen.queryByText(forgotPasswordSent)).toBeNull();
});

test("a network failure shows the general message and keeps the form", async () => {
  vi.mocked(auth.resetPasswordForEmail).mockResolvedValue(
    refusedWith(networkFailure()),
  );

  await submit();

  expect((await screen.findByRole("alert")).textContent).toBe(generalMessage);
  expect(screen.getByRole("button", { name: "Email me a link" })).toBeDefined();
});
