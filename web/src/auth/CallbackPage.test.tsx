import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { expect, test, vi } from "vitest";
import {
  click,
  networkFailure,
  refusal,
  renderAt,
  session,
  type,
  withSession,
} from "@/test/helpers";
import { auth, confirmationAuth } from "./client";
import {
  confirmationLinkSent,
  emailConfirmed,
  generalMessage,
  messageFor,
  notAskedFor,
  openLinkAgain,
} from "./messages";

const signUpLink = "/auth/callback#type=signup&token_hash=placeholder";
const recoveryLink = "/auth/callback#type=recovery&token_hash=placeholder";

function signInHref() {
  return within(screen.getByRole("main"))
    .getByRole("link", { name: "Sign in" })
    .getAttribute("href");
}

function refusedWith(error: Error | null) {
  return { data: { user: null, session: null }, error } as never;
}

function confirmationReturns(error: Error | null) {
  vi.mocked(confirmationAuth.verifyOtp).mockResolvedValue(refusedWith(error));
  vi.mocked(confirmationAuth.signOut).mockResolvedValue({ error: null });
}

function recoveryReturns(error: Error | null) {
  vi.mocked(auth.verifyOtp).mockImplementation(async () => {
    if (!error) withSession(session);
    return refusedWith(error);
  });
}

test("a link without values asks to open it again and sends nothing", async () => {
  await renderAt("/auth/callback");

  expect(screen.getByText(openLinkAgain)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
  expect(signInHref()).toBe("/sign-in");
  expect(auth.verifyOtp).not.toHaveBeenCalled();
  expect(confirmationAuth.verifyOtp).not.toHaveBeenCalled();
});

test.each([
  ["type email", "type=email&token_hash=placeholder"],
  ["type invite", "type=invite&token_hash=placeholder"],
  ["type magiclink", "type=magiclink&token_hash=placeholder"],
  ["type sms", "type=sms&token_hash=placeholder"],
  ["an empty type", "type=&token_hash=placeholder"],
  ["no type", "token_hash=placeholder"],
  ["no hash", "type=signup"],
  ["an empty hash", "type=signup&token_hash="],
  ["garbage", "%%%==&&"],
  ["an upper-case type", "type=SIGNUP&token_hash=placeholder"],
])("%s is refused without a call", async (_name, fragment) => {
  const router = await renderAt(`/auth/callback#${fragment}`);

  expect(screen.getByText(openLinkAgain)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
  expect(window.location.hash).toBe("");
  expect(router.state.location.pathname).toBe("/auth/callback");
  expect(auth.verifyOtp).not.toHaveBeenCalled();
  expect(confirmationAuth.verifyOtp).not.toHaveBeenCalled();
});

test("removes the fragment from the address and sends nothing until the button is pressed", async () => {
  await renderAt(signUpLink);

  expect(window.location.href).toBe("http://localhost:3000/auth/callback");
  expect(JSON.stringify(window.history.state)).not.toContain("placeholder");
  expect(localStorage.length + sessionStorage.length).toBe(0);
  expect(
    screen.getByRole("heading", { level: 1, name: "Confirm your email" }),
  ).toBeDefined();
  expect(screen.getByText(notAskedFor)).toBeDefined();
  expect(auth.verifyOtp).not.toHaveBeenCalled();
  expect(confirmationAuth.verifyOtp).not.toHaveBeenCalled();
});

test("the address is already clean when the call is sent", async () => {
  let addressAtCall = "";
  vi.mocked(confirmationAuth.verifyOtp).mockImplementation(async () => {
    addressAtCall = window.location.href;
    return refusedWith(null);
  });
  vi.mocked(confirmationAuth.signOut).mockResolvedValue({ error: null });
  await renderAt(signUpLink);

  click("Confirm my email");

  await screen.findByText(emailConfirmed);
  expect(addressAtCall).toBe("http://localhost:3000/auth/callback");
});

test("keeps the search part of the address and drops only the fragment", async () => {
  await renderAt(
    `/auth/callback?a=1${signUpLink.slice("/auth/callback".length)}`,
  );

  expect(window.location.search).toBe("?a=1");
  expect(window.location.hash).toBe("");
  expect(
    screen.getByRole("button", { name: "Confirm my email" }),
  ).toBeDefined();
});

test("pressing the button twice sends once", async () => {
  let finish: () => void = () => undefined;
  vi.mocked(confirmationAuth.verifyOtp).mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = () => resolve(refusedWith(null));
      }),
  );
  vi.mocked(confirmationAuth.signOut).mockResolvedValue({ error: null });
  await renderAt(signUpLink);

  const button = screen.getByRole("button", {
    name: "Confirm my email",
  }) as HTMLButtonElement;
  fireEvent.click(button);
  fireEvent.click(button);

  expect(button.disabled).toBe(true);
  expect(confirmationAuth.verifyOtp).toHaveBeenCalledTimes(1);
  await act(async () => finish());
  await screen.findByText(emailConfirmed);
  expect(confirmationAuth.verifyOtp).toHaveBeenCalledTimes(1);
});

test("confirming the sign-up signs nobody in and ends the session it returns", async () => {
  const order: string[] = [];
  vi.mocked(confirmationAuth.verifyOtp).mockImplementation(async () => {
    order.push("verify");
    return refusedWith(null);
  });
  vi.mocked(confirmationAuth.signOut).mockImplementation(async () => {
    order.push("sign out");
    return { error: null };
  });
  const router = await renderAt(signUpLink);

  click("Confirm my email");

  await screen.findByText(emailConfirmed);
  expect(confirmationAuth.verifyOtp).toHaveBeenCalledWith({
    type: "signup",
    token_hash: "placeholder",
  });
  expect(confirmationAuth.signOut).toHaveBeenCalledWith({ scope: "local" });
  expect(order).toEqual(["verify", "sign out"]);
  expect(auth.verifyOtp).not.toHaveBeenCalled();
  expect(auth.signOut).not.toHaveBeenCalled();
  expect(
    screen.getByRole("heading", { level: 1, name: "Email confirmed" }),
  ).toBeDefined();
  expect(signInHref()).toBe("/sign-in");
  expect(router.state.location.pathname).toBe("/auth/callback");
});

test("confirming leaves the user who is signed in on this browser signed in", async () => {
  confirmationReturns(null);
  const router = await renderAt(signUpLink, session);

  click("Confirm my email");

  await screen.findByText(emailConfirmed);
  expect(auth.verifyOtp).not.toHaveBeenCalled();
  expect(auth.signOut).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
  expect(router.state.location.pathname).toBe("/auth/callback");
});

test("the session is ended even when the call fails", async () => {
  vi.mocked(confirmationAuth.verifyOtp).mockRejectedValue(
    new TypeError("Failed to fetch"),
  );
  vi.mocked(confirmationAuth.signOut).mockResolvedValue({ error: null });
  await renderAt(signUpLink);

  click("Confirm my email");

  await screen.findByRole("alert");
  expect(confirmationAuth.signOut).toHaveBeenCalledWith({ scope: "local" });
});

test("a reset link signs in and goes to the password page", async () => {
  recoveryReturns(null);
  const router = await renderAt(recoveryLink);

  expect(
    screen.getByRole("heading", { level: 1, name: "Reset your password" }),
  ).toBeDefined();
  click("Choose a new password");

  await screen.findByRole("heading", { name: "Choose a new password" });
  expect(auth.verifyOtp).toHaveBeenCalledWith({
    type: "recovery",
    token_hash: "placeholder",
  });
  expect(confirmationAuth.verifyOtp).not.toHaveBeenCalled();
  expect(router.state.location.pathname).toBe("/reset-password");
  expect(window.location.href).toBe("http://localhost:3000/reset-password");
});

test("a reset link works for a visitor who is already signed in", async () => {
  recoveryReturns(null);
  const router = await renderAt(recoveryLink, session);

  expect(router.state.location.pathname).toBe("/auth/callback");
  click("Choose a new password");

  await waitFor(() =>
    expect(router.state.location.pathname).toBe("/reset-password"),
  );
});

test("a sign-up link that was already used offers sign-in and a new link", async () => {
  confirmationReturns(refusal("otp_expired"));
  vi.mocked(auth.resend).mockResolvedValue(refusedWith(null));
  await renderAt(signUpLink);

  click("Confirm my email");

  expect((await screen.findByRole("alert")).textContent).toBe(
    messageFor("otp_expired"),
  );
  expect(screen.queryByRole("button", { name: "Confirm my email" })).toBeNull();
  expect(signInHref()).toBe("/sign-in");
  type("Email", "a@example.com");
  click("Send a new link");

  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe(confirmationLinkSent),
  );
  expect(auth.resend).toHaveBeenCalledWith({
    type: "signup",
    email: "a@example.com",
  });
  expect(document.body.textContent).not.toContain("a@example.com");
});

test.each([
  ["a sent email", null],
  ["an address that has no account", null],
  ["the email limit", refusal("over_email_send_rate_limit", 429)],
  ["an address that is already confirmed", refusal("user_already_exists")],
])(
  "asking for a new sign-up link gives the same answer for %s",
  async (_name, error) => {
    confirmationReturns(refusal("otp_expired"));
    vi.mocked(auth.resend).mockResolvedValue(refusedWith(error));
    await renderAt(signUpLink);
    click("Confirm my email");
    await screen.findByRole("alert");

    type("Email", "a@example.com");
    click("Send a new link");

    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(confirmationLinkSent),
    );
    expect(screen.queryByText("Enter a valid email address.")).toBeNull();
  },
);

test("a new sign-up link needs a valid email address", async () => {
  confirmationReturns(refusal("otp_expired"));
  await renderAt(signUpLink);
  click("Confirm my email");
  await screen.findByRole("alert");

  type("Email", "nope");
  click("Send a new link");

  await screen.findByText("Enter a valid email address.");
  expect(auth.resend).not.toHaveBeenCalled();
});

test("a new sign-up link that cannot be sent says why", async () => {
  confirmationReturns(refusal("otp_expired"));
  vi.mocked(auth.resend).mockResolvedValue(refusedWith(networkFailure()));
  await renderAt(signUpLink);
  click("Confirm my email");
  await screen.findByRole("alert");

  type("Email", "a@example.com");
  click("Send a new link");

  await waitFor(() =>
    expect(screen.getAllByRole("alert")[1]?.textContent).toBe(
      "We couldn't reach the sign-in service.",
    ),
  );
  expect(screen.getByRole("status").textContent).toBe("");
});

test("a reset link that was already used offers sign-in and a new link", async () => {
  recoveryReturns(refusal("otp_expired"));
  await renderAt(recoveryLink);

  click("Choose a new password");

  expect((await screen.findByRole("alert")).textContent).toBe(
    messageFor("otp_expired"),
  );
  expect(
    screen.queryByRole("button", { name: "Choose a new password" }),
  ).toBeNull();
  expect(signInHref()).toBe("/sign-in");
  expect(
    screen.getByRole("link", { name: "Send a new link" }).getAttribute("href"),
  ).toBe("/forgot-password");
  expect(screen.queryByLabelText("Email")).toBeNull();
});

test("a signed-in visitor with a used reset link can open the form to ask for a new one", async () => {
  recoveryReturns(refusal("otp_expired"));
  const router = await renderAt(recoveryLink, session);
  click("Choose a new password");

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
  ["an error with no code", refusal(""), generalMessage],
])(
  "%s keeps the button, because the link is not spent",
  async (_name, error, message) => {
    confirmationReturns(error);
    await renderAt(signUpLink);

    click("Confirm my email");

    expect((await screen.findByRole("alert")).textContent).toBe(message);
    const button = screen.getByRole("button", {
      name: "Confirm my email",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(false);
    expect(document.body.textContent).not.toContain("Supabase says");

    confirmationReturns(null);
    click("Confirm my email");

    await screen.findByText(emailConfirmed);
    expect(confirmationAuth.verifyOtp).toHaveBeenCalledTimes(2);
  },
);

test("a reset link that cannot be checked keeps its button", async () => {
  recoveryReturns(networkFailure());
  await renderAt(recoveryLink);

  click("Choose a new password");

  expect((await screen.findByRole("alert")).textContent).toBe(
    "We couldn't reach the sign-in service.",
  );
  expect(
    screen.getByRole("button", { name: "Choose a new password" }),
  ).toBeDefined();
});

test("the email is confirmed even when ending the session throws", async () => {
  vi.mocked(confirmationAuth.verifyOtp).mockResolvedValue(refusedWith(null));
  vi.mocked(confirmationAuth.signOut).mockRejectedValue(
    new TypeError("Failed to fetch"),
  );
  await renderAt(signUpLink);

  click("Confirm my email");

  await screen.findByText(emailConfirmed);
  expect(screen.queryByRole("alert")).toBeNull();
});

const newerRecoveryFragment = "type=recovery&token_hash=newer";

async function newerLinkArrives(fragment = newerRecoveryFragment) {
  await act(async () => {
    window.location.hash = fragment;
  });
}

function buttonNamed(name: string) {
  return screen.getByRole("button", { name }) as HTMLButtonElement;
}

async function expectNewestLinkReadyAndNothingSent() {
  await screen.findByRole("heading", { level: 1, name: "Reset your password" });
  expect(window.location.href).toBe("http://localhost:3000/auth/callback");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(buttonNamed("Choose a new password").disabled).toBe(false);
  expect(auth.verifyOtp).not.toHaveBeenCalled();
  expect(confirmationAuth.verifyOtp).not.toHaveBeenCalled();
}

async function pressNewestRecoveryLink() {
  recoveryReturns(null);
  click("Choose a new password");
  await waitFor(() =>
    expect(auth.verifyOtp).toHaveBeenCalledWith({
      type: "recovery",
      token_hash: "newer",
    }),
  );
}

test("a link opened on the page after one without values replaces it", async () => {
  await renderAt("/auth/callback");
  expect(screen.getByText(openLinkAgain)).toBeDefined();

  await newerLinkArrives();

  await expectNewestLinkReadyAndNothingSent();
  expect(screen.queryByText(openLinkAgain)).toBeNull();
  await pressNewestRecoveryLink();
});

test("a link opened on the page replaces one that was not pressed", async () => {
  await renderAt(signUpLink);

  await newerLinkArrives();

  await expectNewestLinkReadyAndNothingSent();
  expect(screen.queryByRole("button", { name: "Confirm my email" })).toBeNull();
  await pressNewestRecoveryLink();
  expect(confirmationAuth.verifyOtp).not.toHaveBeenCalled();
});

test("a link opened on the page replaces an expired one", async () => {
  confirmationReturns(refusal("otp_expired"));
  await renderAt(signUpLink);
  click("Confirm my email");
  await screen.findByRole("heading", { name: "Link expired" });
  vi.mocked(confirmationAuth.verifyOtp).mockClear();

  await newerLinkArrives();

  await expectNewestLinkReadyAndNothingSent();
  expect(screen.queryByText(messageFor("otp_expired"))).toBeNull();
  await pressNewestRecoveryLink();
});

test("a link opened on the page replaces a confirmed one", async () => {
  confirmationReturns(null);
  await renderAt(signUpLink);
  click("Confirm my email");
  await screen.findByText(emailConfirmed);
  vi.mocked(confirmationAuth.verifyOtp).mockClear();

  await newerLinkArrives();

  await expectNewestLinkReadyAndNothingSent();
  expect(screen.queryByText(emailConfirmed)).toBeNull();
  await pressNewestRecoveryLink();
});

test("a link opened while a sign-up request runs starts over and ignores its answer", async () => {
  let finish: () => void = () => undefined;
  vi.mocked(confirmationAuth.verifyOtp).mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = () => resolve(refusedWith(null));
      }),
  );
  vi.mocked(confirmationAuth.signOut).mockResolvedValue({ error: null });
  await renderAt(signUpLink);
  click("Confirm my email");

  await newerLinkArrives();

  await screen.findByRole("heading", { level: 1, name: "Reset your password" });
  expect(buttonNamed("Choose a new password").disabled).toBe(false);
  expect(auth.verifyOtp).not.toHaveBeenCalled();
  await act(async () => finish());
  expect(screen.queryByText(emailConfirmed)).toBeNull();
  expect(buttonNamed("Choose a new password").disabled).toBe(false);
  expect(window.location.hash).toBe("");
});

test("a link opened while a reset request runs does not follow its answer", async () => {
  let finish: () => void = () => undefined;
  vi.mocked(auth.verifyOtp).mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = () => resolve(refusedWith(null));
      }),
  );
  const router = await renderAt(recoveryLink);
  click("Choose a new password");

  await newerLinkArrives("type=signup&token_hash=newer");

  await screen.findByRole("heading", { level: 1, name: "Confirm your email" });
  expect(buttonNamed("Confirm my email").disabled).toBe(false);
  expect(confirmationAuth.verifyOtp).not.toHaveBeenCalled();
  await act(async () => finish());
  expect(router.state.location.pathname).toBe("/auth/callback");
  expect(buttonNamed("Confirm my email").disabled).toBe(false);
  expect(window.location.hash).toBe("");
});

test("a fragment with nothing usable in it replaces a pending link and is cleared", async () => {
  await renderAt(signUpLink);

  await newerLinkArrives("type=magiclink&token_hash=newer");

  await screen.findByText(openLinkAgain);
  expect(window.location.href).toBe("http://localhost:3000/auth/callback");
  expect(screen.queryByRole("button")).toBeNull();
});

test("links opened one after another keep only the newest", async () => {
  await renderAt(signUpLink);

  await newerLinkArrives("type=recovery&token_hash=middle");
  await newerLinkArrives();

  await expectNewestLinkReadyAndNothingSent();
  await pressNewestRecoveryLink();
  expect(auth.verifyOtp).toHaveBeenCalledTimes(1);
});

async function leaveAndGoBack(router: Awaited<ReturnType<typeof renderAt>>) {
  await router.navigate({ to: "/forgot-password" });
  await screen.findByRole("heading", { name: "Forgot your password?" });
  window.history.back();
  await screen.findByRole("heading", { name: "Open the link again" });
}

test("going Back to the page after leaving it does not bring an unpressed link back", async () => {
  const router = await renderAt(signUpLink);
  expect(
    screen.getByRole("button", { name: "Confirm my email" }),
  ).toBeDefined();

  await leaveAndGoBack(router);

  expect(screen.queryByRole("button")).toBeNull();
  expect(confirmationAuth.verifyOtp).not.toHaveBeenCalled();
});

test("going Back to the page after leaving it does not bring a confirmed link back", async () => {
  confirmationReturns(null);
  const router = await renderAt(signUpLink);
  click("Confirm my email");
  await screen.findByText(emailConfirmed);

  await leaveAndGoBack(router);

  expect(screen.queryByRole("button")).toBeNull();
  expect(confirmationAuth.verifyOtp).toHaveBeenCalledTimes(1);
});
