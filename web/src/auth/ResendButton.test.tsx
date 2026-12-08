import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { networkFailure, refusal } from "@/test/helpers";
import { auth } from "./client";
import { generalMessage, messageFor } from "./messages";
import { ResendButton } from "./ResendButton";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "Date"] });
});

afterEach(() => {
  vi.useRealTimers();
});

function button() {
  return screen.getByRole("button", {
    name: "Send it again",
  }) as HTMLButtonElement;
}

function wait(seconds: number) {
  act(() => void vi.advanceTimersByTime(seconds * 1000));
}

async function press() {
  await act(async () => {
    fireEvent.click(button());
  });
}

function resendReturns(error: Error | null) {
  vi.mocked(auth.resend).mockResolvedValue({
    data: { user: null, session: null },
    error,
  } as never);
}

test("is ready at once when no email has just been sent", () => {
  render(<ResendButton email="a@example.com" lockedAtStart={false} />);

  expect(button().disabled).toBe(false);
});

test("waits a minute after the first email, counting down", () => {
  render(<ResendButton email="a@example.com" lockedAtStart />);

  expect(button().disabled).toBe(true);
  expect(screen.getByText(/in 60 seconds/)).toBeDefined();

  wait(59);
  expect(button().disabled).toBe(true);
  expect(screen.getByText(/in 1 seconds/)).toBeDefined();

  wait(1);
  expect(button().disabled).toBe(false);
  expect(screen.queryByText(/You can send it again/)).toBeNull();
});

test("sends once, then waits a minute again", async () => {
  resendReturns(null);
  render(<ResendButton email="a@example.com" lockedAtStart={false} />);

  await press();

  expect(auth.resend).toHaveBeenCalledTimes(1);
  expect(auth.resend).toHaveBeenCalledWith({
    type: "signup",
    email: "a@example.com",
  });
  expect(screen.getByRole("status").textContent).toBe(
    "We sent it again. Check your email.",
  );
  expect(button().disabled).toBe(true);
  wait(60);
  expect(button().disabled).toBe(false);
});

test("shows the rate limit as sent", async () => {
  resendReturns(refusal("over_email_send_rate_limit"));
  render(<ResendButton email="a@example.com" lockedAtStart={false} />);

  await press();

  expect(screen.getByRole("status").textContent).toBe(
    "We sent it again. Check your email.",
  );
  expect(button().disabled).toBe(true);
});

test("shows our own message for a refusal", async () => {
  resendReturns(refusal("over_request_rate_limit"));
  render(<ResendButton email="a@example.com" lockedAtStart={false} />);

  await press();

  expect(screen.getByRole("status").textContent).toBe(
    messageFor("over_request_rate_limit"),
  );
  expect(document.body.textContent).not.toContain("Supabase says");
  expect(button().disabled).toBe(false);
});

test.each([
  ["a network failure", () => resendReturns(networkFailure())],
  [
    "a thrown error",
    () => vi.mocked(auth.resend).mockRejectedValue(new TypeError("offline")),
  ],
])("shows the general message for %s", async (_name, arrange) => {
  arrange();
  render(<ResendButton email="a@example.com" lockedAtStart={false} />);

  await press();

  expect(screen.getByRole("status").textContent).toBe(generalMessage);
  expect(button().disabled).toBe(false);
  expect(screen.queryByText(/You can send it again/)).toBeNull();
});

test("can be tried again at once after a failed send", async () => {
  vi.mocked(auth.resend).mockRejectedValueOnce(new TypeError("offline"));
  resendReturns(null);
  render(<ResendButton email="a@example.com" lockedAtStart={false} />);

  await press();
  await press();

  expect(auth.resend).toHaveBeenCalledTimes(2);
  expect(screen.getByRole("status").textContent).toBe(
    "We sent it again. Check your email.",
  );
  expect(button().disabled).toBe(true);
});

test("is disabled while the request runs, so it cannot be pressed twice", async () => {
  let finish: (value: never) => void = () => undefined;
  vi.mocked(auth.resend).mockReturnValue(
    new Promise<never>((resolve) => {
      finish = resolve;
    }),
  );
  render(<ResendButton email="a@example.com" lockedAtStart={false} />);

  await press();
  expect(button().disabled).toBe(true);
  fireEvent.click(button());
  expect(auth.resend).toHaveBeenCalledTimes(1);

  await act(async () => {
    finish({
      data: { user: null, session: null },
      error: networkFailure(),
    } as never);
  });
  expect(button().disabled).toBe(false);
});
