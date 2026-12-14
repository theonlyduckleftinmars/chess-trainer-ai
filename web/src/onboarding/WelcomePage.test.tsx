import { focusManager } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, test } from "vitest";
import {
  aGoal,
  aSync,
  chesscomAccount,
  failure,
  fakeServer,
  lichessAccount,
  page,
  reply,
  unverifiedLichessAccount,
  verifiedAt,
} from "@/test/fakeServer";
import { click, mainNav, renderAt, session, type } from "@/test/helpers";
import { reviewGoals } from "@/test/goalItems";
import { APP_NAME } from "@/lib/appName";

afterEach(() => {
  focusManager.setFocused(undefined);
});

type Server = ReturnType<typeof fakeServer>;

function emptyAccount(overrides: Parameters<typeof fakeServer>[0] = {}) {
  return fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
    ...overrides,
  });
}

function linkedAccount(
  sync: unknown,
  overrides: Parameters<typeof fakeServer>[0] = {},
) {
  return fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(sync),
    ...overrides,
  });
}

async function openWelcome() {
  const router = await renderAt("/welcome", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());
  return router;
}

function linkFrom(username: string) {
  type("Username", username);
  click("Link and import");
}

function bodyOf(server: Server, key: string) {
  return server.calls.find((call) => call.key === key)?.body;
}

test("step 1 asks for a site and a username and can be skipped", async () => {
  emptyAccount();
  await openWelcome();

  expect(document.title).toBe(`Welcome | ${APP_NAME}`);
  expect(
    screen.getByRole("heading", {
      level: 2,
      name: "Step 1 of 3: Link your games",
    }),
  ).toBeDefined();
  expect(
    (screen.getByRole("radio", { name: "chess.com" }) as HTMLInputElement)
      .checked,
  ).toBe(true);
  expect(screen.getByRole("radio", { name: "Lichess" })).toBeDefined();
  expect(screen.getByLabelText("Username")).toBeDefined();
  expect(screen.getByRole("button", { name: "Skip for now" })).toBeDefined();
  expect(document.activeElement).toBe(
    screen.getByRole("heading", { level: 1, name: "Welcome" }),
  );
});

test("checks the username before sending anything", async () => {
  const server = emptyAccount();
  await openWelcome();

  linkFrom("x");

  await screen.findByText(
    "Use 2 to 30 letters, numbers, hyphens or underscores.",
  );
  expect(screen.getByLabelText("Username").getAttribute("aria-invalid")).toBe(
    "true",
  );
  expect(server.keys()).not.toContain("PUT /chess-accounts/chesscom");
});

test.each([
  ["chesscom", "chess.com"],
  ["lichess", "Lichess"],
] as const)(
  "links %s with the trimmed username, asks for a sync and moves to step 2",
  async (site, name) => {
    let linked: unknown[] = [];
    const account = {
      site,
      username: "rook_roller",
      last_synced_at: null,
      verified_at: verifiedAt,
    };
    const server = fakeServer({
      "GET /chess-accounts": () => reply(linked),
      "GET /goals": () => reply([]),
      "GET /syncs/latest": () => reply(aSync({ site })),
      [`PUT /chess-accounts/${site}`]: () => {
        linked = [account];
        return reply(account);
      },
      "POST /syncs": () => reply(aSync({ site }), 202),
    });
    await openWelcome();
    fireEvent.click(screen.getByRole("radio", { name }));

    linkFrom("  Rook_Roller  ");

    await screen.findByText(
      `Waiting to import rook_roller's games from ${name}.`,
    );
    expect(bodyOf(server, `PUT /chess-accounts/${site}`)).toEqual({
      username: "Rook_Roller",
    });
    expect(bodyOf(server, "POST /syncs")).toEqual({ site });
    expect(server.keys().filter((key) => key.startsWith("P"))).toEqual([
      `PUT /chess-accounts/${site}`,
      "POST /syncs",
    ]);
    expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe(
      site,
    );
    expect(
      (screen.getByLabelText("Time control") as HTMLSelectElement).value,
    ).toBe("rapid");
    expect(
      (screen.getByLabelText("Rating now") as HTMLInputElement).value,
    ).toBe("");
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
      ),
    );
  },
);

test.each([
  [409, "different_username_linked", "A different username is already linked"],
  [422, "invalid_request", "Check what you entered and try again."],
  [429, "rate_limited", "Too many requests. Wait a moment and try again."],
  [503, "service_unavailable", "The service is unavailable."],
  [401, "unauthorized", "Sign in again to continue."],
])(
  "a %i %s answer to linking stays on step 1 with its message and request ID",
  async (status, code, text) => {
    const server = emptyAccount({
      "PUT /chess-accounts/chesscom": () => failure(status, code, "req-link"),
    });
    await openWelcome();

    linkFrom("rook_roller");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-link");
    expect(
      screen.getByRole("heading", { name: "Step 1 of 3: Link your games" }),
    ).toBeDefined();
    expect(server.keys()).not.toContain("POST /syncs");
    expect(document.body.textContent).not.toContain("The server says");
  },
);

test("linking works but starting the import fails: step 2 says so and can try again", async () => {
  let linked: unknown[] = [];
  let starts = 0;
  const server = fakeServer({
    "GET /chess-accounts": () => reply(linked),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(null),
    "PUT /chess-accounts/chesscom": () => {
      linked = [chesscomAccount];
      return reply(chesscomAccount);
    },
    "POST /syncs": () => {
      starts += 1;
      return starts === 1
        ? failure(429, "sync_limit_reached", "req-sync")
        : reply(aSync(), 202);
    },
  });
  await openWelcome();

  linkFrom("rook_roller");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("hourly limit");
  expect(alert.textContent).toContain("Request ID: req-sync");
  expect(
    screen.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
  ).toBeDefined();
  server.calls.length = 0;
  linked = [chesscomAccount];
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));

  await screen.findByText(
    "Waiting to import rook_roller's games from chess.com.",
  );
  expect(server.keys()).toContain("POST /syncs");
  expect(server.keys()).not.toContain("PUT /chess-accounts/chesscom");
});

test("starting an import that is already running shows its progress instead of an error", async () => {
  let linked: unknown[] = [];
  const server = fakeServer({
    "GET /chess-accounts": () => reply(linked),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () =>
      reply(aSync({ status: "running", imported_count: 12 })),
    "PUT /chess-accounts/chesscom": () => {
      linked = [chesscomAccount];
      return reply(chesscomAccount);
    },
    "POST /syncs": () => failure(409, "sync_already_running", "req-running"),
  });
  await openWelcome();

  linkFrom("rook_roller");

  await screen.findByText(
    "Importing rook_roller's games from chess.com: 12 games so far.",
  );
  expect(screen.queryByRole("alert")).toBeNull();
  expect(server.keys()).toContain("POST /syncs");
});

test("an import already running for another site still tells the user to wait", async () => {
  let linked: unknown[] = [];
  fakeServer({
    "GET /chess-accounts": () => reply(linked),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () =>
      reply(aSync({ site: "lichess", status: "running" })),
    "PUT /chess-accounts/chesscom": () => {
      linked = [chesscomAccount];
      return reply(chesscomAccount);
    },
    "POST /syncs": () => failure(409, "sync_already_running", "req-other"),
  });
  await openWelcome();

  linkFrom("rook_roller");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("An import is already running");
  expect(alert.textContent).toContain("Request ID: req-other");
});

test("skipping goes to step 2 without an import line and with chess.com and Rapid", async () => {
  const server = emptyAccount();
  await openWelcome();

  click("Skip for now");

  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
  expect(server.keys()).not.toContain("GET /syncs/latest");
  expect(
    screen.queryByText("Waiting to import rook_roller's games from chess.com."),
  ).toBeNull();
  expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe(
    "chesscom",
  );
  expect(
    (screen.getByLabelText("Time control") as HTMLSelectElement).value,
  ).toBe("rapid");
  await waitFor(() =>
    expect(document.activeElement).toBe(
      screen.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
    ),
  );
});

test.each([
  [
    aSync({ status: "queued" }),
    "Waiting to import rook_roller's games from chess.com.",
  ],
  [
    aSync({ status: "running", imported_count: 34 }),
    "Importing rook_roller's games from chess.com: 34 games so far.",
  ],
  [
    aSync({ status: "running", imported_count: 1 }),
    "Importing rook_roller's games from chess.com: 1 game so far.",
  ],
  [
    aSync({ status: "done", imported_count: 40, skipped_count: 6 }),
    "Imported 40 games from rook_roller on chess.com. 6 skipped: no rating or not standard chess.",
  ],
  [
    aSync({ status: "done", imported_count: 12 }),
    "Imported 12 games from rook_roller on chess.com.",
  ],
  [
    aSync({ status: "done" }),
    "No new rated standard games were found for rook_roller on chess.com.",
  ],
])("the import line for %j reads %s", async (sync, text) => {
  linkedAccount(sync);
  await openWelcome();

  await screen.findByText(text);
});

test("an import line that has not started offers to start it", async () => {
  const server = linkedAccount(null, {
    "POST /syncs": () => reply(aSync(), 202),
  });
  await openWelcome();
  await screen.findByText("The import hasn't started.");

  click("Start the import");

  await screen.findByText(
    "Waiting to import rook_roller's games from chess.com.",
  );
  expect(bodyOf(server, "POST /syncs")).toEqual({ site: "chesscom" });
});

test("a sync of another site is not shown as this account's import", async () => {
  linkedAccount(aSync({ site: "lichess", status: "done", imported_count: 9 }));
  await openWelcome();

  await screen.findByText("The import hasn't started.");
});

test("a failed import with no error code is treated as an internal error", async () => {
  linkedAccount(aSync({ status: "failed", error_code: null }));
  await openWelcome();

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Something went wrong on our side.");
});

test.each([
  ["site_busy", "The site is busy right now. Try again in a minute."],
  ["site_unavailable", "The site isn't answering. Try again later."],
  ["site_bad_response", "The site sent something we couldn't read."],
  ["sync_timed_out", "The import took too long. Try again."],
  ["queue_unavailable", "We couldn't start the import."],
  ["account_not_linked", "Link an account for this site first."],
  ["internal_error", "Something went wrong on our side."],
  ["something_new", "Something went wrong. Check your connection"],
])(
  "a failed import with %s says %s and offers to try again",
  async (code, text) => {
    const server = linkedAccount(
      aSync({ status: "failed", error_code: code }),
      {
        "POST /syncs": () => reply(aSync(), 202),
      },
    );
    await openWelcome();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(
      screen.queryByRole("button", { name: "Change username" }),
    ).toBeNull();
    click("Try again");

    await screen.findByText(
      "Waiting to import rook_roller's games from chess.com.",
    );
    expect(server.keys()).toContain("POST /syncs");
  },
);

test("an unknown username offers Change username, which unlinks and returns to step 1", async () => {
  let linked = true;
  const server = fakeServer({
    "GET /chess-accounts": () => reply(linked ? [chesscomAccount] : []),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () =>
      reply(aSync({ status: "failed", error_code: "unknown_username" })),
    "DELETE /chess-accounts/chesscom": () => {
      linked = false;
      return reply(null);
    },
  });
  await openWelcome();
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "We couldn't find rook_roller on chess.com.",
  );
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();

  click("Change username");

  await screen.findByRole("heading", { name: "Step 1 of 3: Link your games" });
  expect(server.keys()).toContain("DELETE /chess-accounts/chesscom");
  await waitFor(() =>
    expect(document.activeElement).toBe(
      screen.getByRole("heading", { name: "Step 1 of 3: Link your games" }),
    ),
  );
});

test("Change username unlinks without asking when nothing was ever imported", async () => {
  linkedAccount(aSync({ status: "failed", error_code: "unknown_username" }), {
    "DELETE /chess-accounts/chesscom": () => reply(null),
  });
  await openWelcome();

  click("Change username");

  expect(screen.queryByRole("dialog")).toBeNull();
});

describe("Change username after games were imported", () => {
  const imported = {
    ...chesscomAccount,
    last_synced_at: "2026-12-01T10:00:00Z",
  };

  function importedAccount(overrides: Parameters<typeof fakeServer>[0] = {}) {
    let linked = true;
    return fakeServer({
      "GET /chess-accounts": () => reply(linked ? [imported] : []),
      "GET /goals": () => reply([]),
      "GET /syncs/latest": () =>
        reply(aSync({ status: "failed", error_code: "unknown_username" })),
      "DELETE /chess-accounts/chesscom": () => {
        linked = false;
        return reply(null);
      },
      ...overrides,
    });
  }

  test("asks first, says what is lost and sends nothing on Cancel", async () => {
    const server = importedAccount();
    await openWelcome();
    await screen.findByRole("button", { name: "Change username" });

    click("Change username");

    const dialog = screen.getByRole("dialog", { name: "Unlink chess.com?" });
    expect(dialog.textContent).toContain(
      "deletes the games imported from rook_roller",
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.keys()).not.toContain("DELETE /chess-accounts/chesscom");
    expect(
      screen.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
    ).toBeDefined();
  });

  test("unlinks and returns to step 1 once confirmed", async () => {
    const server = importedAccount();
    await openWelcome();
    await screen.findByRole("button", { name: "Change username" });
    click("Change username");

    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Unlink",
      }),
    );

    await screen.findByRole("heading", {
      name: "Step 1 of 3: Link your games",
    });
    expect(server.keys()).toContain("DELETE /chess-accounts/chesscom");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("a refused unlink closes the dialog and says why", async () => {
    importedAccount({
      "DELETE /chess-accounts/chesscom": () =>
        failure(409, "sync_in_progress", "req-del"),
    });
    await openWelcome();
    await screen.findByRole("button", { name: "Change username" });
    click("Change username");

    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Unlink",
      }),
    );

    await screen.findByText(/An import is running for this site/);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("Request ID: req-del")).toBeDefined();
  });
});

test("a double click on Link and import links once and asks for one sync", async () => {
  let linked: unknown[] = [];
  const server = fakeServer({
    "GET /chess-accounts": () => reply(linked),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(aSync()),
    "PUT /chess-accounts/chesscom": () => {
      linked = [chesscomAccount];
      return reply(chesscomAccount);
    },
    "POST /syncs": () => reply(aSync(), 202),
  });
  await openWelcome();
  type("Username", "rook_roller");
  const button = screen.getByRole("button", { name: "Link and import" });

  fireEvent.click(button);
  fireEvent.click(button);

  await screen.findByText(
    "Waiting to import rook_roller's games from chess.com.",
  );
  expect(server.count("PUT /chess-accounts/chesscom")).toBe(1);
  expect(server.count("POST /syncs")).toBe(1);
});

test("Change username refused during a sync shows why", async () => {
  fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () =>
      reply(aSync({ status: "failed", error_code: "unknown_username" })),
    "DELETE /chess-accounts/chesscom": () =>
      failure(409, "sync_in_progress", "req-del"),
  });
  await openWelcome();
  await screen.findByRole("button", { name: "Change username" });

  click("Change username");

  await screen.findByText(/An import is running for this site/);
  expect(screen.getByText("Request ID: req-del")).toBeDefined();
});

test("a failed load of the accounts shows the message, the request ID and a way to retry", async () => {
  let up = false;
  fakeServer({
    "GET /chess-accounts": () =>
      up ? reply([]) : failure(500, "internal_error", "req-load"),
    "GET /goals": () => reply([]),
  });
  await openWelcome();

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Something went wrong on our side.");
  expect(alert.textContent).toContain("Request ID: req-load");
  up = true;
  click("Try again");

  await screen.findByRole("heading", { name: "Step 1 of 3: Link your games" });
});

test("a failed reread of the accounts keeps step 2 and what was typed, and says so", async () => {
  let up = true;
  emptyAccount({
    "GET /chess-accounts": () =>
      up ? reply([]) : failure(500, "internal_error", "req-reread"),
  });
  await openWelcome();
  click("Skip for now");
  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
  type("Rating now", "850");
  up = false;

  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-reread");
  expect(
    screen.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
  ).toBeDefined();
  expect((screen.getByLabelText("Rating now") as HTMLInputElement).value).toBe(
    "850",
  );
  up = true;
  click("Try again");

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect((screen.getByLabelText("Rating now") as HTMLInputElement).value).toBe(
    "850",
  );
});

test("step 2 checks the ratings and saves the goal, then lists the games", async () => {
  const server = emptyAccount({
    "PUT /goals/chesscom/blitz": () =>
      reply({
        site: "chesscom",
        time_class: "blitz",
        current_rating: 850,
        goal_rating: 1000,
      }),
  });
  const router = await openWelcome();
  click("Skip for now");
  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });

  click("Save and see my games");
  expect(
    await screen.findAllByText("Enter a rating from 100 to 3500."),
  ).toHaveLength(2);
  expect(server.keys()).not.toContain("PUT /goals/chesscom/blitz");
  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "blitz" },
  });
  type("Rating now", "50");
  type("Goal rating", "3600");
  click("Save and see my games");
  expect(
    await screen.findAllByText("Enter a rating from 100 to 3500."),
  ).toHaveLength(2);
  type("Rating now", "850");
  type("Goal rating", "1000");
  click("Save and see my games");

  await waitFor(() => expect(router.state.location.pathname).toBe("/games"));
  expect(bodyOf(server, "PUT /goals/chesscom/blitz")).toEqual({
    current_rating: 850,
    goal_rating: 1000,
  });
});

test.each([
  ["goals", "GET /goals"],
  ["accounts", "GET /chess-accounts"],
])(
  "the games page opens with the goal and the import time that onboarding just made, not the old ones, while the %s are read again",
  async (_, held) => {
    let linked: unknown[] = [];
    let saved = false;
    let release = () => {};
    const reread = new Promise<void>((resolve) => (release = resolve));
    const goal = {
      site: "chesscom",
      time_class: "rapid",
      current_rating: 850,
      goal_rating: 1000,
    };
    const wait = async (key: string) => {
      if (saved && key === held) await reread;
    };
    const server = fakeServer({
      "GET /chess-accounts": async () => {
        await wait("GET /chess-accounts");
        return reply(
          linked.map((account) => ({
            ...(account as object),
            last_synced_at: saved ? new Date().toISOString() : null,
          })),
        );
      },
      "GET /goals": async () => {
        await wait("GET /goals");
        return reply(saved ? [goal] : []);
      },
      "GET /syncs/latest": () =>
        reply(aSync({ status: "done", imported_count: 4 })),
      "GET /games": () => page([]),
      "PUT /chess-accounts/chesscom": () => {
        linked = [chesscomAccount];
        return reply(chesscomAccount);
      },
      "POST /syncs": () => reply(aSync(), 202),
      "PUT /goals/chesscom/rapid": () => {
        saved = true;
        return reply(goal);
      },
    });
    const router = await openWelcome();
    linkFrom("rook_roller");
    await screen.findByText("Imported 4 games from rook_roller on chess.com.");
    type("Rating now", "850");
    type("Goal rating", "1000");
    const before = server.count(held);

    click("Save and see my games");
    await waitFor(() => expect(server.count(held)).toBeGreaterThan(before));

    expect(screen.queryByText(/No goal set/)).toBeNull();
    expect(screen.queryByText(/Not imported yet/)).toBeNull();
    release();
    await waitFor(() => expect(router.state.location.pathname).toBe("/games"));
    await waitFor(() =>
      expect(reviewGoals()).toEqual(["chess.com Rapid 850 to 1000"]),
    );
    expect(screen.getByText("Imported just now")).toBeDefined();
  },
);

test("a goal that was saved still opens the games page when reading the goals again fails", async () => {
  let saved = false;
  emptyAccount({
    "GET /goals": () =>
      saved ? failure(503, "service_unavailable") : reply([]),
    "GET /games": () => page([]),
    "PUT /goals/chesscom/rapid": () => {
      saved = true;
      return reply(aGoal());
    },
  });
  const router = await openWelcome();
  click("Skip for now");
  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
  type("Rating now", "850");
  type("Goal rating", "1000");

  click("Save and see my games");

  await waitFor(() => expect(router.state.location.pathname).toBe("/games"));
});

test("a refused goal stays on step 2 with the message and request ID", async () => {
  emptyAccount({
    "PUT /goals/chesscom/rapid": () =>
      failure(422, "invalid_request", "req-goal"),
  });
  const router = await openWelcome();
  click("Skip for now");
  await screen.findByRole("heading", { name: "Step 2 of 3: Set a goal" });
  type("Rating now", "850");
  type("Goal rating", "1000");

  click("Save and see my games");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Check what you entered and try again.");
  expect(alert.textContent).toContain("Request ID: req-goal");
  expect(router.state.location.pathname).toBe("/welcome");
});

test("leaving after step 1 for the games page keeps the import going", async () => {
  linkedAccount(aSync({ status: "running", imported_count: 3 }));
  const router = await openWelcome();
  await screen.findByText(
    "Importing rook_roller's games from chess.com: 3 games so far.",
  );

  within(mainNav("wide")).getByRole("link", { name: "Games" }).click();

  await waitFor(() => expect(router.state.location.pathname).toBe("/games"));
});

test("a new Lichess link waits for verifying: no import starts and step 2 offers Verify", async () => {
  let linked: unknown[] = [];
  const server = fakeServer({
    "GET /chess-accounts": () => reply(linked),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(null),
    "PUT /chess-accounts/lichess": () => {
      linked = [unverifiedLichessAccount];
      return reply(unverifiedLichessAccount);
    },
    "POST /syncs": () => reply(aSync({ site: "lichess" }), 202),
  });
  await openWelcome();
  fireEvent.click(screen.getByRole("radio", { name: "Lichess" }));

  linkFrom("Rook_Roller");

  await screen.findByText("Verify your Lichess account to start the import.");
  expect(
    screen.getByRole("button", { name: "Verify with Lichess" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { level: 2, name: "Step 2 of 3: Set a goal" }),
  ).toBeDefined();
  expect(screen.queryByText("The import hasn't started.")).toBeNull();
  expect(screen.queryByRole("button", { name: "Start the import" })).toBeNull();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(server.count("POST /syncs")).toBe(0);
});

test("a verified Lichess account on step 2 still offers to start the import", async () => {
  fakeServer({
    "GET /chess-accounts": () => reply([lichessAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(null),
  });
  await openWelcome();

  expect(
    screen.getByRole("button", { name: "Start the import" }),
  ).toBeDefined();
  expect(screen.queryByText(/Verify your Lichess account/)).toBeNull();
});

test("an unverified Lichess account on step 2 asks to verify even after a sync failed as not verified", async () => {
  const server = fakeServer({
    "GET /chess-accounts": () => reply([unverifiedLichessAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () =>
      reply(
        aSync({
          site: "lichess",
          status: "failed",
          error_code: "account_not_verified",
        }),
      ),
  });
  await openWelcome();

  expect(
    screen.getByText("Verify your Lichess account to start the import."),
  ).toBeDefined();
  expect(
    screen.getByRole("button", { name: "Verify with Lichess" }),
  ).toBeDefined();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  expect(server.count("POST /syncs")).toBe(0);
});

test("step 2 with Verify to press has one primary button, the goal form's, and Verify is a secondary", async () => {
  fakeServer({
    "GET /chess-accounts": () => reply([unverifiedLichessAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(null),
  });
  await openWelcome();

  const primaries = [
    ...document.querySelectorAll<HTMLElement>(
      'main button[data-variant="default"]',
    ),
  ];
  expect(primaries.map((button) => button.textContent)).toEqual([
    "Save and see my games",
  ]);
  expect(
    screen
      .getByRole("button", { name: "Verify with Lichess" })
      .getAttribute("data-variant"),
  ).toBe("secondary");
});
