import { screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import {
  aGoal,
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
  goals: Parameters<typeof fakeServer>[0][string] = () => reply([aGoal()]),
) {
  let done = false;
  return fakeServer({
    "GET /chess-accounts": () =>
      reply([done || verified ? lichessAccount : unverifiedLichessAccount]),
    "GET /goals": goals,
    "GET /syncs/latest": () => reply(null),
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
    "That Lichess sign-in expired or wasn't recognised. Start again.",
  );
  expect(alert.textContent).toContain("Request ID: req-replay");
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
    "That Lichess sign-in expired or wasn't recognised. Start again.",
  );
  expect(server.count(FINISH)).toBe(0);
  expect(window.location.search).toBe("");
});

test("a refusal from Lichess shows our words and none of its own", async () => {
  const server = backend(async () => reply(lichessAccount));
  const refusal = `error=access_denied&error_description=evil+words+%3Cscript%3E&state=${stateOf("denied")}`;

  await renderAt(`/settings/lichess?${refusal}`, session);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Start again.");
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

test.each([
  ["the API refuses a state it already used", addressOf(stateOf("used"))],
  ["a reload has no pair left in the address", "/settings/lichess"],
])(
  "%s, and the account is verified by then: success, no alert",
  async (_name, address) => {
    const server = backend(
      async () => failure(400, "lichess_state_invalid"),
      true,
    );

    await renderAt(address, session);

    await settings();
    await screen.findByText(/Your Lichess account is verified\./);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(server.count("GET /chess-accounts")).toBeGreaterThan(1);
  },
);

test("an expired state with the account still unverified keeps the failure", async () => {
  backend(async () => failure(400, "lichess_state_invalid"));

  await renderAt("/settings/lichess", session);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Start again.");
  expect(screen.queryByText(/is verified/)).toBeNull();
});

test("an expired state keeps the failure when the accounts cannot be read", async () => {
  fakeServer({
    "GET /chess-accounts": () => failure(500, "internal_error"),
    "GET /goals": () => reply([aGoal()]),
  });

  await renderAt("/settings/lichess", session);

  await settings();
  const alerts = await screen.findAllByRole("alert");
  expect(
    alerts.some((alert) => alert.textContent?.includes("Start again.")),
  ).toBe(true);
  expect(screen.queryByText(/is verified/)).toBeNull();
});

test("only an expired state is read as success: a mismatch stays a failure on a verified account", async () => {
  backend(async () => failure(409, "lichess_account_mismatch"), true);

  await renderAt(addressOf(stateOf("mismatch")), session);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "You signed in to a different Lichess account",
  );
  expect(screen.queryByText(/Your Lichess account is verified\./)).toBeNull();
});

async function welcome() {
  return screen.findByRole("heading", { level: 1, name: "Welcome" });
}

test("with no goal saved yet, a good return lands on the welcome page with a verified line and no import started", async () => {
  const server = backend(
    async () => reply(lichessAccount),
    false,
    () => reply([]),
  );

  const router = await renderAt(addressOf(stateOf("onboard")), session);

  await welcome();
  expect(router.state.location.pathname).toBe("/welcome");
  await screen.findByText("Your Lichess account is verified.");
  expect(
    screen.getByRole("button", { name: "Start the import" }),
  ).toBeDefined();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(server.count("POST /syncs")).toBe(0);
  expect(window.location.href).not.toContain(CODE);
});

test("with no goal saved yet, a refused return lands on the welcome page with our words above the Verify button", async () => {
  backend(
    async () => failure(409, "lichess_account_mismatch", "req-onboard"),
    false,
    () => reply([]),
  );

  const router = await renderAt(addressOf(stateOf("onboardfail")), session);

  await welcome();
  expect(router.state.location.pathname).toBe("/welcome");
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "You signed in to a different Lichess account",
  );
  expect(alert.textContent).toContain("Request ID: req-onboard");
  const verify = screen.getByRole("button", { name: "Verify with Lichess" });
  expect(
    alert.compareDocumentPosition(verify) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(pageText()).not.toContain("The server says");
});

test("the welcome page says the result once", async () => {
  backend(
    async () => reply(lichessAccount),
    false,
    () => reply([]),
  );
  await renderAt(addressOf(stateOf("welcomeonce")), session);
  await screen.findByText("Your Lichess account is verified.");

  await waitFor(() => expect(window.history.state.lichessVerify).toBe(false));
});

test("when the goals cannot be read, the return goes to Settings as before", async () => {
  backend(
    async () => reply(lichessAccount),
    false,
    () => failure(500, "internal_error"),
  );

  const router = await renderAt(addressOf(stateOf("nogoals")), session);

  await settings();
  expect(router.state.location.pathname).toBe("/settings");
  await screen.findByText(/Your Lichess account is verified\./);
});

test("a code and state that look like numbers reach the API exactly as sent", async () => {
  const server = backend(async () => reply(lichessAccount));
  const state = "7".repeat(43);

  await renderAt(`/settings/lichess?code=1e5&state=${state}`, session);

  await screen.findByText(/Your Lichess account is verified\./);
  expect(server.calls.find((c) => c.key === FINISH)?.body).toEqual({
    code: "1e5",
    state,
  });
});
