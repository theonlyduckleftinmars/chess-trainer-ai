import { screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import {
  failure,
  fakeServer,
  lichessAccount,
  reply,
  unverifiedLichessAccount,
} from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";

vi.mock("@/lib/leave", () => ({ leaveTo: vi.fn() }));

const FINISH = "POST /chess-accounts/lichess/verify/finish";
const stateOf = (name: string) => name.padEnd(43, "x");
const CODE = "liu_AbC123-xyz";
const SECRETS = ["liu_AbC123-xyz", "access_denied", "<script>", "evil words"];

function addressOf(state: string, extra = "") {
  return `/settings/lichess?code=${CODE}&state=${state}${extra}`;
}

function gate() {
  let open!: () => void;
  const opened = new Promise<void>((resolve) => (open = resolve));
  return { opened, open };
}

function backend(
  finish: Parameters<typeof fakeServer>[0][string],
  verified = false,
) {
  let done = false;
  return fakeServer({
    "GET /chess-accounts": () =>
      reply([done || verified ? lichessAccount : unverifiedLichessAccount]),
    "GET /goals": () => reply([]),
    [FINISH]: async (call) => {
      const answer = await finish(call);
      done = answer.ok;
      return answer;
    },
  });
}

function pageText() {
  return document.body.textContent ?? "";
}

async function settings() {
  return screen.findByRole("heading", { level: 1, name: "Settings" });
}

test("a good return posts the pair once, clears the address, and lands on Settings with a success line", async () => {
  const answer = gate();
  const server = backend(async () => {
    await answer.opened;
    return reply(lichessAccount);
  });
  const state = stateOf("good");

  const router = await renderAt(addressOf(state), session);

  await screen.findByRole("heading", {
    level: 1,
    name: "Verifying your Lichess account",
  });
  await waitFor(() => expect(server.count(FINISH)).toBe(1));
  expect(window.location.search).toBe("");
  expect(window.location.pathname).toBe("/settings/lichess");
  expect(server.calls.find((c) => c.key === FINISH)?.body).toEqual({
    code: CODE,
    state,
  });

  answer.open();

  await settings();
  expect(router.state.location.pathname).toBe("/settings");
  expect(window.location.href).not.toContain(CODE);
  expect(window.location.href).not.toContain(state);
  await screen.findByText(/Your Lichess account is verified\./);
  await screen.findByText("Verified");
  expect(server.count(FINISH)).toBe(1);
  expect(screen.queryByRole("alert")).toBeNull();
});

test("the return page replaces its history entry, so Back does not come back to it", async () => {
  backend(async () => reply(lichessAccount));
  const before = window.history.length;

  await renderAt(addressOf(stateOf("history")), session);
  await settings();

  expect(window.history.length).toBeLessThanOrEqual(before + 1);
  expect(window.location.pathname).toBe("/settings");
});

test("a double effect posts the pair once and shows no error after the success", async () => {
  const server = backend(async () => reply(lichessAccount));

  await renderAt(addressOf(stateOf("strict")), session, undefined, true);

  await settings();
  await screen.findByText(/Your Lichess account is verified\./);
  await new Promise((resolve) => setTimeout(resolve, 100));
  expect(server.count(FINISH)).toBe(1);
  expect(screen.queryByRole("alert")).toBeNull();
});

test("returning to the same address again in the same page does not post again or show an error", async () => {
  const server = backend(async () => reply(lichessAccount));
  const address = addressOf(stateOf("again"));
  const router = await renderAt(address, session);
  await screen.findByText(/Your Lichess account is verified\./);

  router.history.push(address);

  await screen.findByRole("heading", {
    level: 1,
    name: "Verifying your Lichess account",
  });
  await settings();
  expect(server.count(FINISH)).toBe(1);
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a replayed state the API no longer knows gives our own words and nothing the API said", async () => {
  const server = backend(async () =>
    failure(400, "lichess_state_invalid", "req-replay"),
  );

  await renderAt(addressOf(stateOf("replayed")), session);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "That Lichess sign-in expired or wasn't recognised. Start again from Settings.",
  );
  expect(pageText()).not.toContain("The server says");
  expect(screen.queryByText(/is verified/)).toBeNull();
  expect(server.count(FINISH)).toBe(1);
  expect(screen.getByText("Not verified, so syncing is paused.")).toBeDefined();
});

test.each([
  [
    409,
    "lichess_account_mismatch",
    "You signed in to a different Lichess account than the one you linked.",
  ],
  [
    409,
    "account_claimed",
    "This Lichess account is already verified by another Chess Coach user.",
  ],
  [409, "account_not_linked", "Link an account for this site first."],
  [
    429,
    "verify_limit_reached",
    "You've tried to verify too many times this hour. Try again later.",
  ],
  [503, "site_busy", "The site is busy right now. Try again in a minute."],
  [503, "site_unavailable", "The site isn't answering. Try again later."],
  [500, "a_code_nobody_planned", "Something went wrong"],
])(
  "a %i %s answer ends on Settings with our message",
  async (status, code, words) => {
    backend(async () => failure(status, code));

    await renderAt(addressOf(stateOf(`fail-${code}`)), session);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(words);
    expect(pageText()).not.toContain("The server says");
    await settings();
  },
);

test("a network failure ends on Settings with the network message", async () => {
  fakeServer({
    "GET /chess-accounts": () => reply([unverifiedLichessAccount]),
    "GET /goals": () => reply([]),
    [FINISH]: () => Promise.reject(new TypeError("no network")),
  });

  await renderAt(addressOf(stateOf("offline")), session);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("We couldn't reach the server.");
});

test.each([
  ["no query at all", "/settings/lichess"],
  ["no code", `/settings/lichess?state=${stateOf("nocode")}`],
  ["no state", `/settings/lichess?code=${CODE}`],
  ["a state that is too short", `/settings/lichess?code=${CODE}&state=abc`],
  [
    "a state that is too long",
    `/settings/lichess?code=${CODE}&state=${stateOf("long")}x`,
  ],
  [
    "a state with other characters",
    `/settings/lichess?code=${CODE}&state=${"a b".padEnd(43, "x")}`,
  ],
  ["an empty code", `/settings/lichess?code=&state=${stateOf("empty")}`],
  [
    "a code with other characters",
    `/settings/lichess?code=a%20b%3Cscript%3E&state=${stateOf("chars")}`,
  ],
  [
    "a code that is too long",
    `/settings/lichess?code=${"a".repeat(257)}&state=${stateOf("big")}`,
  ],
])("%s posts nothing and says to start again", async (_name, address) => {
  const server = backend(async () => reply(lichessAccount));

  await renderAt(address, session);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "That Lichess sign-in expired or wasn't recognised. Start again from Settings.",
  );
  expect(server.count(FINISH)).toBe(0);
  expect(window.location.search).toBe("");
});

test("a refusal from Lichess shows our words and none of its own", async () => {
  const server = backend(async () => reply(lichessAccount));
  const refusal = `error=access_denied&error_description=evil+words+%3Cscript%3E&state=${stateOf("denied")}`;

  await renderAt(`/settings/lichess?${refusal}`, session);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Start again from Settings.");
  for (const secret of SECRETS) expect(pageText()).not.toContain(secret);
  expect(window.location.href).not.toContain("evil");
  expect(server.count(FINISH)).toBe(0);
});

test("extra query words never reach the page or the API", async () => {
  const server = backend(async () => reply(lichessAccount));
  const state = stateOf("extra");

  await renderAt(
    addressOf(state, "&error_description=evil+words&iss=x"),
    session,
  );

  await screen.findByText(/Your Lichess account is verified\./);
  expect(server.calls.find((c) => c.key === FINISH)?.body).toEqual({
    code: CODE,
    state,
  });
  expect(pageText()).not.toContain("evil words");
});

test("the notice is said once and not again after a reload of Settings", async () => {
  backend(async () => reply(lichessAccount));
  await renderAt(addressOf(stateOf("once")), session);
  await screen.findByText(/Your Lichess account is verified\./);

  await waitFor(() => expect(window.history.state.lichessVerify).toBe(false));
});

test("a signed-out visit goes to sign-in with the query dropped and posts nothing", async () => {
  const server = backend(async () => reply(lichessAccount));
  const state = stateOf("signedout");

  const router = await renderAt(addressOf(state));

  expect(router.state.location.pathname).toBe("/sign-in");
  expect(router.state.location.search).toEqual({ redirect: "/settings" });
  expect(window.location.href).not.toContain(CODE);
  expect(window.location.href).not.toContain(state);
  expect(server.count(FINISH)).toBe(0);
});
