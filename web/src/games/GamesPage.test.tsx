import { focusManager } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import {
  aGame,
  aGoal,
  aSync,
  chesscomAccount,
  failure,
  lichessAccount,
  page,
  reply,
} from "@/test/fakeServer";
import {
  gameDatabase,
  gamesBackend,
  openGames,
  shownIds,
} from "@/test/gamesServer";
import { click, clickLink, type } from "@/test/helpers";
import { accountLines, reviewGoals } from "@/test/goalItems";
import { APP_NAME } from "@/lib/appName";

const minutesAgo = (minutes: number) =>
  new Date(Date.now() - minutes * 60_000).toISOString();

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

const day = (n: number) => `2026-12-${String(n).padStart(2, "0")}T12:00:00Z`;

function showAgain() {
  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
}

function syncButton(name: string) {
  return screen.getByRole("button", { name }) as HTMLButtonElement;
}

test("opens on its own title with focus on the heading and no account to show", async () => {
  gamesBackend({ "GET /chess-accounts": () => reply([]) });
  await openGames();

  const heading = screen.getByRole("heading", { level: 1 });
  expect(heading.textContent).toBe("Your games");
  expect(document.title).toBe(`Your games | ${APP_NAME}`);
  expect(document.activeElement).toBe(heading);
});

test("with no linked account it asks for one, with the link form and the goal line", async () => {
  const server = gamesBackend({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });
  await openGames();

  expect(
    screen.getByText(
      "Link your chess.com or Lichess account to see your games.",
    ),
  ).toBeDefined();
  expect(screen.getByLabelText("Username")).toBeDefined();
  expect(screen.getByRole("radio", { name: "Lichess" })).toBeDefined();
  expect(screen.getByRole("button", { name: "Link and import" })).toBeDefined();
  expect(screen.getByText("No goal set.")).toBeDefined();
  expect(screen.queryByRole("button", { name: /^Sync/ })).toBeNull();
  expect(server.keys()).not.toContain("GET /games");
  expect(server.keys()).not.toContain("GET /syncs/latest");
});

test("linking from the list links the account, starts the import and shows it", async () => {
  let linked: unknown[] = [];
  const server = gamesBackend({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/lichess": () => {
      linked = [lichessAccount];
      return reply(lichessAccount);
    },
    "POST /syncs": () => reply(aSync({ site: "lichess" }), 202),
  });
  await openGames();

  fireEvent.click(screen.getByRole("radio", { name: "Lichess" }));
  type("Username", "  Rook_Roller ");
  click("Link and import");

  await screen.findByText("Not imported yet");
  await screen.findByText("Waiting to start.");
  expect(
    server.calls.find((call) => call.key === "PUT /chess-accounts/lichess")
      ?.body,
  ).toEqual({ username: "Rook_Roller" });
  expect(server.calls.find((call) => call.key === "POST /syncs")?.body).toEqual(
    { site: "lichess" },
  );
});

test("after linking from the list the focus moves to the new account's status line", async () => {
  let linked: unknown[] = [];
  gamesBackend({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/chesscom": () => {
      linked = [chesscomAccount];
      return reply(chesscomAccount);
    },
    "POST /syncs": () => reply(aSync(), 202),
    "GET /syncs/latest": () => reply(linked.length > 0 ? aSync() : null),
  });
  await openGames();
  const field = screen.getByLabelText("Username");
  type("Username", "rook_roller");
  field.focus();

  fireEvent.submit(field.closest("form") as HTMLFormElement);

  await screen.findByText("Waiting to start.");
  await waitFor(() =>
    expect(document.activeElement?.textContent).toBe("Waiting to start."),
  );
});

function viewport(wide: boolean) {
  const original = window.matchMedia;
  window.matchMedia = (query) =>
    ({
      ...original(query),
      matches: wide && query === "(min-width: 64rem)",
    }) as MediaQueryList;
  return () => {
    window.matchMedia = original;
  };
}

test.each([
  ["a phone", false],
  ["a desktop", true],
] as const)(
  "after linking on %s the focus reaches the status line as soon as its card shows, and not before",
  async (_name, wide) => {
    const restore = viewport(wide);
    try {
      let linked: unknown[] = [];
      let release = () => {};
      const held = new Promise<void>((resolve) => (release = resolve));
      gamesBackend({
        "GET /chess-accounts": () => reply(linked),
        "PUT /chess-accounts/chesscom": () => {
          linked = [chesscomAccount];
          return reply(chesscomAccount);
        },
        "POST /syncs": () => reply(aSync(), 202),
        "GET /syncs/latest": () => reply(linked.length > 0 ? aSync() : null),
        "GET /games": async (call) => {
          if (linked.length > 0) await held;
          return page([], { page: Number(call.url.searchParams.get("page")) });
        },
      });
      await openGames();
      const field = screen.getByLabelText("Username");
      type("Username", "rook_roller");
      field.focus();

      fireEvent.submit(field.closest("form") as HTMLFormElement);

      await screen.findByText("Waiting to start.");
      await screen.findByText("Loading your games...");
      const side = screen.getByRole("complementary", {
        name: "Goals, accounts and puzzles",
      });
      expect(side.classList.contains("max-lg:hidden")).toBe(!wide);
      if (wide) {
        await waitFor(() =>
          expect(document.activeElement?.textContent).toBe("Waiting to start."),
        );
      } else {
        expect(document.activeElement?.textContent).not.toBe(
          "Waiting to start.",
        );
      }

      release();

      await waitFor(() =>
        expect(document.activeElement?.textContent).toBe("Waiting to start."),
      );
      expect(side.classList.contains("max-lg:hidden")).toBe(false);
    } finally {
      restore();
    }
  },
);

test("when linking works but the import is refused the account is shown with the reason, and Sync tries again", async () => {
  let linked: unknown[] = [];
  gamesBackend({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/chesscom": () => {
      linked = [chesscomAccount];
      return reply(chesscomAccount);
    },
    "POST /syncs": () => failure(503, "queue_unavailable", "req-start"),
  });
  await openGames();
  type("Username", "rook_roller");

  click("Link and import");

  const sync = await screen.findByRole("button", { name: "Sync chess.com" });
  const line = sync.closest("li") as HTMLElement;
  const alert = within(line).getByRole("alert");
  expect(alert.textContent).toContain("We couldn't start the import.");
  expect(alert.textContent).toContain("Request ID: req-start");
  await waitFor(() =>
    expect(document.activeElement?.contains(alert)).toBe(true),
  );
  await waitFor(() => expect((sync as HTMLButtonElement).disabled).toBe(false));
});

test.each([
  [409, "different_username_linked", "A different username is already linked"],
  [429, "rate_limited", "Too many requests."],
  [503, "service_unavailable", "The service is unavailable."],
])(
  "a %i %s answer to linking stays on the form with its message and request ID",
  async (status, code, text) => {
    gamesBackend({
      "GET /chess-accounts": () => reply([]),
      "PUT /chess-accounts/chesscom": () => failure(status, code, "req-link"),
    });
    await openGames();

    type("Username", "rook_roller");
    click("Link and import");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-link");
    expect(
      screen.getByRole("button", { name: "Link and import" }),
    ).toBeDefined();
  },
);

test("shows one status line with its own Sync button for each linked account", async () => {
  gamesBackend({
    "GET /chess-accounts": () =>
      reply([
        { ...chesscomAccount, last_synced_at: minutesAgo(2) },
        lichessAccount,
      ]),
  });
  await openGames();

  const lines = accountLines();
  expect(lines).toHaveLength(2);
  expect(within(lines[0]).getByText("chess.com")).toBeDefined();
  expect(within(lines[0]).getByText("Imported 2 min ago")).toBeDefined();
  expect(
    within(lines[0]).getByRole("button", { name: "Sync chess.com" }),
  ).toBeDefined();
  expect(within(lines[1]).getByText("Not imported yet")).toBeDefined();
  expect(
    within(lines[1]).getByRole("button", { name: "Sync Lichess" }),
  ).toBeDefined();
  expect(screen.getAllByRole("button", { name: /^Sync/ })).toHaveLength(2);
  expect(screen.getAllByText("Sync")).toHaveLength(2);
});

test.each([
  [null, "Not imported yet"],
  [minutesAgo(0.2), "Imported just now"],
  [minutesAgo(59), "Imported 59 min ago"],
  [minutesAgo(61), "Imported 1 hour ago"],
  [minutesAgo(60 * 25), "Imported 1 day ago"],
])("the status line for a last sync of %s reads %s", async (at, text) => {
  gamesBackend({
    "GET /chess-accounts": () =>
      reply([{ ...chesscomAccount, last_synced_at: at }]),
  });
  await openGames();

  expect(screen.getByText(text)).toBeDefined();
});

test.each([
  ["queued", true],
  ["running", true],
  ["done", false],
  ["failed", false],
] as const)(
  "with the latest sync %s every Sync button is %s disabled",
  async (status, disabled) => {
    gamesBackend({
      "GET /chess-accounts": () => reply([chesscomAccount, lichessAccount]),
      "GET /syncs/latest": () =>
        reply(
          aSync({
            status,
            error_code: status === "failed" ? "site_busy" : null,
          }),
        ),
    });
    await openGames();

    for (const name of ["Sync chess.com", "Sync Lichess"]) {
      expect(syncButton(name).disabled).toBe(disabled);
    }
  },
);

test("with no sync yet every Sync button is enabled", async () => {
  gamesBackend({
    "GET /chess-accounts": () => reply([chesscomAccount, lichessAccount]),
  });
  await openGames();

  expect(syncButton("Sync chess.com").disabled).toBe(false);
  expect(syncButton("Sync Lichess").disabled).toBe(false);
});

test("the Sync buttons wait for the latest sync to load", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  gamesBackend({
    "GET /syncs/latest": async () => {
      await held;
      return reply(null);
    },
  });
  await openGames();

  expect(syncButton("Sync chess.com").disabled).toBe(true);
  release();
  await waitFor(() =>
    expect(syncButton("Sync chess.com").disabled).toBe(false),
  );
});

test.each([
  [aSync({ status: "queued" }), "Waiting to start."],
  [
    aSync({ status: "running", imported_count: 34, skipped_count: 6 }),
    "Importing... 34 games so far. 6 skipped: no rating or not standard chess.",
  ],
  [
    aSync({ status: "running", imported_count: 1 }),
    "Importing... 1 game so far.",
  ],
  [
    aSync({ status: "done", imported_count: 100, skipped_count: 2 }),
    "Imported your newest 100 games. 2 skipped: no rating or not standard chess.",
  ],
  [
    aSync({ status: "done" }),
    "No new rated standard games found. Play one, then press Sync.",
  ],
])("the sync line for %j reads %s", async (sync, text) => {
  gamesBackend({ "GET /syncs/latest": () => reply(sync) });
  await openGames();

  expect(screen.getByText(text)).toBeDefined();
});

test("a finished sync says how many games are being reviewed, only while any are", async () => {
  let statuses = ["running", "queued", "queued", "done"];
  gamesBackend({
    "GET /syncs/latest": () =>
      reply(aSync({ status: "done", imported_count: 34 })),
    "GET /games": () =>
      page(statuses.map((analysis_status) => aGame({ analysis_status }))),
  });
  await openGames();

  expect(
    screen.getByText(
      "Imported your newest 34 games. 3 games are being reviewed.",
    ),
  ).toBeDefined();
  statuses = ["running", "done", "done", "done"];
  act(() => focusManager.setFocused(true));
  await waitFor(() =>
    expect(
      screen.getByText(
        "Imported your newest 34 games. 1 game is being reviewed.",
      ),
    ).toBeDefined(),
  );
  statuses = ["done", "done", "done", "done"];
  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
  await waitFor(() =>
    expect(screen.getByText("Imported your newest 34 games.")).toBeDefined(),
  );
});

test("a sync of one site is shown on that site's line only", async () => {
  gamesBackend({
    "GET /chess-accounts": () => reply([chesscomAccount, lichessAccount]),
    "GET /syncs/latest": () =>
      reply(aSync({ site: "lichess", status: "running", imported_count: 7 })),
  });
  await openGames();

  const [chesscom, lichess] = accountLines();
  expect(within(chesscom).queryByText(/Importing/)).toBeNull();
  expect(
    within(lichess).getByText("Importing... 7 games so far."),
  ).toBeDefined();
});

test("a failed sync with no error code is treated as an internal error", async () => {
  gamesBackend({
    "GET /syncs/latest": () =>
      reply(aSync({ status: "failed", error_code: null })),
  });
  await openGames();

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Something went wrong on our side.",
  );
});

test.each([
  ["unknown_username", "We couldn't find that username."],
  ["site_busy", "The site is busy right now. Try again in a minute."],
  ["site_unavailable", "The site isn't answering. Try again later."],
  ["site_bad_response", "The site sent something we couldn't read."],
  ["sync_timed_out", "The import took too long. Try again."],
  ["queue_unavailable", "We couldn't start the import."],
  ["account_not_linked", "Link an account for this site first."],
  ["internal_error", "Something went wrong on our side."],
  ["something_new", "Something went wrong. Check your connection"],
])(
  "a failed sync with %s says %s and Try again starts another",
  async (code, text) => {
    let started = false;
    const server = gamesBackend({
      "GET /syncs/latest": () =>
        reply(
          started
            ? aSync({ status: "queued" })
            : aSync({ status: "failed", error_code: code }),
        ),
      "POST /syncs": () => {
        started = true;
        return reply(aSync({ status: "queued" }), 202);
      },
    });
    await openGames();

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain(text);
    click("Try again");

    await screen.findByText("Waiting to start.");
    expect(
      server.calls.find((call) => call.key === "POST /syncs")?.body,
    ).toEqual({ site: "chesscom" });
    expect(screen.queryByRole("alert")).toBeNull();
  },
);

test.each([
  ["unknown_username", "We couldn't find that username."],
  ["site_busy", "The site is busy right now. Try again in a minute."],
  ["sync_timed_out", "The import took too long. Try again."],
])(
  "a failed sync of an account whose daily sync was switched off says %s the same way",
  async (code, text) => {
    gamesBackend({
      "GET /chess-accounts": () =>
        reply([{ ...chesscomAccount, auto_sync_until: null }]),
      "GET /syncs/latest": () =>
        reply(aSync({ status: "failed", error_code: code })),
    });
    await openGames();

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(
      within(alert).getByRole("button", { name: "Try again" }),
    ).toBeDefined();
  },
);

test("an account with a daily sync still on shows the same lines as one without", async () => {
  gamesBackend({
    "GET /chess-accounts": () =>
      reply([
        {
          ...chesscomAccount,
          last_synced_at: minutesAgo(5),
          auto_sync_until: "2099-01-01T00:00:00Z",
        },
      ]),
    "GET /syncs/latest": () =>
      reply(aSync({ status: "done", imported_count: 2 })),
  });
  await openGames();

  expect(screen.getByText("Imported 5 min ago")).toBeDefined();
  expect(screen.getByText(/Imported your newest 2 games/)).toBeDefined();
});

test("pressing Sync starts a sync for that site, shows it waiting and disables every button", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const server = gamesBackend({
    "GET /chess-accounts": () => reply([chesscomAccount, lichessAccount]),
    "POST /syncs": async () => {
      await held;
      return reply(aSync({ site: "lichess", status: "queued" }), 202);
    },
  });
  await openGames();

  click("Sync Lichess");

  await screen.findByText("Waiting to start.");
  expect(syncButton("Sync chess.com").disabled).toBe(true);
  expect(syncButton("Sync Lichess").disabled).toBe(true);
  release();
  await waitFor(() => expect(server.count("POST /syncs")).toBe(1));
  expect(server.calls.find((call) => call.key === "POST /syncs")?.body).toEqual(
    { site: "lichess" },
  );
  const [, lichess] = accountLines();
  await waitFor(() =>
    expect(within(lichess).getByText("Waiting to start.")).toBeDefined(),
  );
  expect(syncButton("Sync chess.com").disabled).toBe(true);
});

test.each([
  [409, "sync_already_running", "An import is already running."],
  [409, "account_not_linked", "Link an account for this site first."],
  [429, "sync_limit_reached", "You've reached the hourly limit for imports."],
  [429, "rate_limited", "Too many requests. Wait a moment and try again."],
  [422, "invalid_request", "Check what you entered and try again."],
  [503, "service_unavailable", "The service is unavailable."],
  [503, "queue_unavailable", "We couldn't start the import."],
  [500, "internal_error", "Something went wrong on our side."],
  [401, "unauthorized", "Sign in again to continue."],
  [500, "something_new", "Something went wrong. Check your connection"],
])(
  "Sync refused with %i %s says %s with the request ID, on its own line",
  async (status, code, text) => {
    const server = gamesBackend({
      "GET /chess-accounts": () => reply([chesscomAccount, lichessAccount]),
      "POST /syncs": () => failure(status, code, "req-sync"),
    });
    await openGames();

    click("Sync chess.com");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-sync");
    const [chesscom, lichess] = accountLines();
    expect(within(chesscom).getByRole("alert")).toBe(alert);
    expect(within(lichess).queryByRole("alert")).toBeNull();
    expect(document.body.textContent).not.toContain("The server says");
    expect(server.count("POST /syncs")).toBe(1);
  },
);

test("a Sync refused because this site is already importing reads the running sync and disables the buttons", async () => {
  let running = false;
  gamesBackend({
    "GET /syncs/latest": () =>
      reply(running ? aSync({ status: "running", imported_count: 3 }) : null),
    "POST /syncs": () => {
      running = true;
      return failure(409, "sync_already_running");
    },
  });
  await openGames();

  click("Sync chess.com");

  await waitFor(() => expect(syncButton("Sync chess.com").disabled).toBe(true));
  expect(screen.getByText(/Importing\.\.\. 3 games so far/)).toBeDefined();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a Sync refused because another site is importing says so and disables the buttons", async () => {
  let running = false;
  gamesBackend({
    "GET /chess-accounts": () => reply([chesscomAccount, lichessAccount]),
    "GET /syncs/latest": () =>
      reply(
        running
          ? aSync({ site: "lichess", status: "running", imported_count: 3 })
          : null,
      ),
    "POST /syncs": () => {
      running = true;
      return failure(409, "sync_already_running");
    },
  });
  await openGames();

  click("Sync chess.com");

  await waitFor(() => expect(syncButton("Sync chess.com").disabled).toBe(true));
  expect(screen.getByRole("alert").textContent).toContain(
    "An import is already running.",
  );
});

test("a Sync that fails to start can be pressed again", async () => {
  let calls = 0;
  const server = gamesBackend({
    "POST /syncs": () => {
      calls += 1;
      return calls === 1
        ? failure(503, "service_unavailable")
        : reply(aSync(), 202);
    },
  });
  await openGames();
  click("Sync chess.com");
  await screen.findByRole("alert");

  click("Sync chess.com");

  await screen.findByText("Waiting to start.");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(server.count("POST /syncs")).toBe(2);
});

test("the goal line gives each goal's site, time control and ratings with a way to change them", async () => {
  gamesBackend({
    "GET /goals": () =>
      reply([
        aGoal(),
        aGoal({
          site: "lichess",
          time_class: "blitz",
          current_rating: 1200,
          goal_rating: 1400,
        }),
      ]),
  });
  await openGames();

  expect(reviewGoals()).toEqual([
    "chess.com Rapid 850 to 1000",
    "Lichess Blitz 1200 to 1400",
  ]);
  expect(
    screen
      .getByRole("link", { name: "Change your goals" })
      .getAttribute("href"),
  ).toBe("/settings");
});

test("the goal line names a chess.com daily goal Daily and a Lichess one Correspondence", async () => {
  gamesBackend({
    "GET /goals": () =>
      reply([
        aGoal({ time_class: "correspondence" }),
        aGoal({ site: "lichess", time_class: "correspondence" }),
      ]),
  });
  await openGames();

  expect(reviewGoals()).toEqual([
    "chess.com Daily 850 to 1000",
    "Lichess Correspondence 850 to 1000",
  ]);
});

test("a single goal is listed the same way", async () => {
  gamesBackend();
  await openGames();

  expect(reviewGoals()).toEqual(["chess.com Rapid 850 to 1000"]);
});

test("with no goal it says so and offers to set one", async () => {
  gamesBackend({ "GET /goals": () => reply([]) });
  await openGames();

  expect(screen.getByText(/No goal set\./)).toBeDefined();
  expect(screen.queryByRole("list", { name: "Review goals" })).toBeNull();
  expect(
    screen.getByRole("link", { name: "Set a goal" }).getAttribute("href"),
  ).toBe("/settings");
});

test("a goal line that cannot load says so with Try again", async () => {
  let up = false;
  gamesBackend({
    "GET /goals": () =>
      up ? reply([aGoal()]) : failure(503, "service_unavailable", "req-goals"),
  });
  await openGames();

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-goals");
  up = true;
  click("Try again");

  await waitFor(() =>
    expect(reviewGoals()).toEqual(["chess.com Rapid 850 to 1000"]),
  );
});

test("when the accounts cannot load it shows one failure with Try again and nothing else", async () => {
  let up = false;
  const server = gamesBackend({
    "GET /chess-accounts": () =>
      up
        ? reply([chesscomAccount])
        : failure(503, "service_unavailable", "req-accounts"),
  });
  await openGames();

  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-accounts");
  expect(screen.getAllByRole("alert")).toHaveLength(1);
  expect(server.keys()).not.toContain("GET /games");
  expect(server.keys()).not.toContain("GET /goals");
  up = true;
  click("Try again");

  await screen.findByRole("button", { name: "Sync chess.com" });
});

test("when the accounts fail to load again the page stays, with a notice whose Try again keeps the player's place", async () => {
  const db = gameDatabase(
    [1, 2, 3, 4, 5].map((n) => aGame({ played_at: day(n) })),
    2,
  );
  let up = true;
  gamesBackend({
    "GET /chess-accounts": () =>
      up
        ? reply([chesscomAccount])
        : failure(503, "service_unavailable", "req-accounts"),
    "GET /games": db.handler,
  });
  await openGames();
  clickLink("Go to next page");
  await waitFor(() => expect(shownIds()).toEqual(db.ids().slice(2, 4)));
  const region = screen.getByRole("region", { name: "Games" });
  const shown = shownIds();

  up = false;
  showAgain();

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-accounts");
  expect(screen.getByRole("region", { name: "Games" })).toBe(region);
  expect(shownIds()).toEqual(shown);
  expect(syncButton("Sync chess.com")).toBeDefined();
  up = true;
  click("Try again");

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(screen.getByRole("region", { name: "Games" })).toBe(region);
  expect(shownIds()).toEqual(shown);
});

test("a goal line that fails to load again keeps the goals, with a notice and Try again", async () => {
  let up = true;
  gamesBackend({
    "GET /goals": () =>
      up ? reply([aGoal()]) : failure(503, "service_unavailable", "req-goals"),
  });
  await openGames();
  expect(reviewGoals()).toEqual(["chess.com Rapid 850 to 1000"]);

  up = false;
  showAgain();

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-goals");
  expect(reviewGoals()).toEqual(["chess.com Rapid 850 to 1000"]);
  up = true;
  click("Try again");

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(reviewGoals()).toEqual(["chess.com Rapid 850 to 1000"]);
});

test("a list with no games keeps saying so when it fails to load again, with a notice", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let up = true;
  gamesBackend({
    "GET /games": () =>
      up ? page([]) : failure(503, "service_unavailable", "req-games"),
  });
  await openGames();
  expect(screen.getByText("No games yet.")).toBeDefined();

  up = false;
  showAgain();
  await act(() => vi.advanceTimersByTimeAsync(6000));

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Request ID: req-games");
  expect(screen.getByText("No games yet.")).toBeDefined();
});
