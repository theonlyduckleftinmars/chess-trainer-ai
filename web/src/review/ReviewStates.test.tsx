import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import {
  aGoal,
  chesscomAccount,
  failure,
  fakeServer,
  page,
  reply,
} from "@/test/fakeServer";
import { click, renderAt, session } from "@/test/helpers";
import {
  announcements,
  boardLabel,
  currentMove,
  expandedRows,
  flagRows,
  markedSquares,
  openRows,
  PANEL,
  panel,
  pieceOn,
  showMistake,
} from "@/test/reviewDom";
import {
  aGameWithoutReview,
  aReviewedGame,
  callsTo,
  openReview,
  REVIEWED_ID,
  REVIEWED_TITLE,
  reviewBackend,
} from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";
import { APP_NAME } from "@/lib/appName";

test("a game with no mistakes says so, still shows the graph, and opens on the first move", async () => {
  reviewBackend(
    aReviewedGame({
      flagged: [],
      counts: { inaccuracy: 0, mistake: 0, blunder: 0 },
    }),
  );
  await openReview();

  expect(screen.getByText("No mistakes at your goal level")).toBeDefined();
  expect(screen.queryByRole("region", { name: PANEL })).toBeNull();
  expect(boardLabel()).toBe("Chess board. After move 1: you played e4.");
  expect(currentMove()).toBe("e4");
  expect(markedSquares()).toEqual([]);
  expect(
    screen.getByRole("img", {
      name: /Your winning chances, from 53% at the start to 98% at the end\. No mistakes\.$/,
    }),
  ).toBeDefined();
});

test("a game whose first move was the mistake opens on the starting position", async () => {
  const game = aReviewedGame({
    flagged: [{ ...reviewedGame.flagged[0], half_move: 1, move: "e2e4" }],
  });
  reviewBackend(game);
  await openReview();

  expect(boardLabel()).toBe(
    "Chess board. Starting position. Your next move, e4, was an inaccuracy.",
  );
  expect(currentMove()).toBeNull();
  expect(markedSquares().sort()).toEqual(["e2", "e4"]);
});

test("two mistakes in a row are two stops", async () => {
  const [first, , , , last] = reviewedGame.flagged;
  const game = aReviewedGame({
    flagged: [
      first,
      { ...first, half_move: 11, move: "b5a4", severity: "blunder" },
      last,
    ],
  });
  reviewBackend(game);
  await openReview();

  expect(expandedRows()).toEqual([true, false, false]);
  click("Next move");
  expect(expandedRows()).toEqual([true, false, false]);
  click("Next move");
  expect(expandedRows()).toEqual([false, true, false]);
  expect(boardLabel()).toContain("Your next move, Ba4, was a blunder.");
  expect(markedSquares().sort()).toEqual(["a4", "b5"]);
  showMistake(0);
  expect(expandedRows()).toEqual([true, false, false]);
  expect(boardLabel()).toContain("Your next move, Nd5");
});

test("a goal with no mistakes at its level and no goal at all say what to do", async () => {
  reviewBackend(aReviewedGame({ goal: null }));
  await openReview();

  expect(screen.queryByText(/^Judged against/)).toBeNull();
  expect(screen.getByText(/^No goal set for chess\.com Blitz\./)).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Set a goal" }).getAttribute("href"),
  ).toBe("/settings");
  expect(openRows()).toHaveLength(1);
});

test.each([
  [
    "chesscom",
    "correspondence",
    /^No goal set for chess\.com Daily\./,
    "Daily",
  ],
  [
    "lichess",
    "correspondence",
    /^No goal set for Lichess Correspondence\./,
    "Correspondence",
  ],
] as const)(
  "a %s %s game names its time control %s",
  async (site, time_class, line, name) => {
    reviewBackend(aReviewedGame({ site, time_class, goal: null }));
    await openReview();

    expect(screen.getByText(line)).toBeDefined();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(
      `, ${name}, `,
    );
  },
);

test("the back link goes to the game list", async () => {
  reviewBackend();
  await openReview();

  expect(
    within(screen.getByRole("main"))
      .getAllByRole("link", { name: "Games" })[0]
      .getAttribute("href"),
  ).toBe("/games");
});

test("a move list it cannot play to the end shows what is valid, says so, and drops what lies beyond", async () => {
  const moves = [...reviewedGame.moves.slice(0, 10), "e1e5", "d4c6"];
  reviewBackend(aReviewedGame({ moves }));
  await openReview();

  expect(screen.getByRole("alert").textContent).toBe(
    "We couldn't read this game's moves after move 5. Showing the game up to there.",
  );
  const list = within(screen.getByRole("region", { name: "Moves" }));
  expect(list.getAllByRole("button")).toHaveLength(10);
  expect(
    screen.getByRole("heading", { name: "Moves to look at" }),
  ).toBeDefined();
  expect(panel().getByText("flagged").textContent).toBe("1 flagged");
  expect(
    screen.getByRole("img", {
      name: /^Your winning chances, from 53% at the start to 54% at the end\. Inaccuracy at move 5\.$/,
    }),
  ).toBeDefined();
  click("Go to the end");
  expect(boardLabel()).toBe(
    "Chess board. After move 5: your opponent played a6.",
  );
});

test("moves that cannot be read do not turn a game with mistakes into one with none", async () => {
  const moves = [...reviewedGame.moves.slice(0, 8), "e1e5"];
  reviewBackend(aReviewedGame({ moves }));
  await openReview();

  expect(screen.getByRole("alert").textContent).toContain("couldn't read");
  expect(screen.queryByText("No mistakes at your goal level")).toBeNull();
  expect(panel().getByText("flagged").textContent).toBe("0 flagged");
  expect(flagRows()).toHaveLength(0);
});

test("a game whose first move cannot be played still shows the starting position and a message", async () => {
  reviewBackend(aReviewedGame({ moves: ["nonsense"], flagged: [] }));
  await openReview();

  expect(screen.getByRole("alert").textContent).toBe(
    "We couldn't read this game's moves.",
  );
  expect(boardLabel()).toBe("Chess board. Starting position.");
  expect(pieceOn("e2")).toBe("wP");
  expect(
    (screen.getByRole("button", { name: "Next move" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
});

test("a game with a move list of one empty move does not crash", async () => {
  reviewBackend(
    aReviewedGame({ moves: [""], flagged: [], win_chances: [50, 50] }),
  );
  await openReview();

  expect(screen.getByRole("alert").textContent).toContain("couldn't read");
  expect(boardLabel()).toBe("Chess board. Starting position.");
});

test.each([
  ["none", "Review this game"],
  ["failed", "Try again"],
] as const)(
  "a game with review status %s shows its board and moves but no graph or mistakes, and %s",
  async (status, button) => {
    reviewBackend(
      aGameWithoutReview({
        analysis_status: status,
        analysis_error: status === "failed" ? "engine_failed" : null,
      }),
    );
    await openReview();

    expect(screen.getByRole("button", { name: button })).toBeDefined();
    expect(screen.queryByText(/^Judged against/)).toBeNull();
    expect(screen.queryByText(/^No goal set/)).toBeNull();
    expect(screen.queryByRole("region", { name: PANEL })).toBeNull();
    expect(
      screen.queryByRole("heading", { name: "Your winning chances" }),
    ).toBeNull();
    expect(screen.queryByRole("img", { name: /winning chances/i })).toBeNull();
    expect(boardLabel()).toBe("Chess board. After move 1: you played e4.");
    expect(
      within(screen.getByRole("region", { name: "Moves" })).getAllByRole(
        "button",
      ),
    ).toHaveLength(69);
  },
);

test.each([
  ["queued", "Waiting for review"],
  ["running", "Reviewing… this takes a minute or two"],
] as const)(
  "a game that is %s says it is being reviewed and offers no button",
  async (status, text) => {
    reviewBackend(aGameWithoutReview({ analysis_status: status }));
    await openReview();

    expect(screen.getByText(text)).toBeDefined();
    expect(
      screen.queryByRole("button", { name: /Review this game|Try again/ }),
    ).toBeNull();
    expect(screen.getByRole("img", { name: /^Chess board\./ })).toBeDefined();
    expect(announcements()).toContain("Reviewing this game.");
  },
);

test.each([
  [
    "engine_unavailable",
    "The review engine isn't available right now. Try again in a few minutes.",
  ],
  ["engine_failed", "The review engine stopped partway. Try again."],
  ["position_timed_out", "One position took too long to review. Try again."],
  [
    "game_timed_out",
    "This game took too long to review. Try again in a few minutes.",
  ],
  [
    "analysis_timed_out",
    "The review took too long and was stopped. Try again.",
  ],
  ["queue_unavailable", "We couldn't start the review. Try again in a minute."],
  ["internal_error", "Something went wrong on our side. Try again later."],
  ["something_new", "Something went wrong. Check your connection"],
  [null, "Something went wrong. Check your connection"],
])("a review that failed with %s says %s", async (code, text) => {
  reviewBackend(
    aGameWithoutReview({ analysis_status: "failed", analysis_error: code }),
  );
  await openReview();

  expect(screen.getByRole("alert").textContent).toContain(
    `Review failed. ${text}`,
  );
  expect(screen.getByRole("button", { name: "Try again" })).toBeDefined();
});

test("Review this game starts the review and the page waits for it", async () => {
  let queued = false;
  const server = reviewBackend(aGameWithoutReview(), {
    [`GET /games/${REVIEWED_ID}`]: () =>
      reply(
        aGameWithoutReview({ analysis_status: queued ? "queued" : "none" }),
      ),
    [`POST /games/${REVIEWED_ID}/analysis`]: () => {
      queued = true;
      return reply({ id: REVIEWED_ID, analysis_status: "queued" }, 202);
    },
  });
  await openReview();

  click("Review this game");

  await screen.findByText("Waiting for review");
  expect(screen.queryByRole("button", { name: "Review this game" })).toBeNull();
  expect(callsTo(server, `POST /games/${REVIEWED_ID}/analysis`)).toHaveLength(
    1,
  );
});

test("Try again on a failed review starts it again and clears the failure", async () => {
  const server = reviewBackend(
    aGameWithoutReview({
      analysis_status: "failed",
      analysis_error: "game_timed_out",
    }),
    {
      [`POST /games/${REVIEWED_ID}/analysis`]: () =>
        reply({ id: REVIEWED_ID, analysis_status: "queued" }, 202),
    },
  );
  await openReview();

  click("Try again");

  await screen.findByText("Waiting for review");
  expect(screen.queryByText(/Review failed/)).toBeNull();
  expect(callsTo(server, `POST /games/${REVIEWED_ID}/analysis`)).toHaveLength(
    1,
  );
});

test("Review this game cannot be pressed twice while its request is out", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const server = reviewBackend(aGameWithoutReview(), {
    [`POST /games/${REVIEWED_ID}/analysis`]: async () => {
      await held;
      return reply({ id: REVIEWED_ID, analysis_status: "queued" }, 202);
    },
  });
  await openReview();
  const button = screen.getByRole("button", { name: "Review this game" });

  expect(button.hasAttribute("aria-busy")).toBe(false);
  fireEvent.click(button);
  await waitFor(() =>
    expect((button as HTMLButtonElement).disabled).toBe(true),
  );
  expect(button.getAttribute("aria-busy")).toBe("true");
  fireEvent.click(button);
  release();

  const waiting = await screen.findByText("Waiting for review");
  expect(waiting.hasAttribute("aria-busy")).toBe(false);
  expect(callsTo(server, `POST /games/${REVIEWED_ID}/analysis`)).toHaveLength(
    1,
  );
});

test.each([
  [409, "already_reviewed", "This game has already been reviewed."],
  [409, "analysis_in_progress", "This game is already waiting for a review"],
  [503, "service_unavailable", "The service is unavailable."],
  [500, "something_new", "Something went wrong. Check your connection"],
])(
  "a review refused with %i %s says %s and keeps the button",
  async (status, code, text) => {
    const server = reviewBackend(aGameWithoutReview(), {
      [`POST /games/${REVIEWED_ID}/analysis`]: () =>
        failure(status, code, "req-start"),
    });
    await openReview();

    click("Review this game");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-start");
    expect(document.body.textContent).not.toContain("The server says");
    expect(
      (
        screen.getByRole("button", {
          name: "Review this game",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false);
    await waitFor(() =>
      expect(callsTo(server, `GET /games/${REVIEWED_ID}`)).toHaveLength(2),
    );
  },
);

const LIMIT_LINE =
  "You've reached today's review limit. Reviews start again tomorrow (UTC).";

function announced() {
  return screen
    .getAllByRole("status")
    .map((node) => node.textContent)
    .filter((text) => text === LIMIT_LINE);
}

test.each([
  { status: "none", error: null, button: "Review this game" },
  { status: "failed", error: "engine_failed", button: "Try again" },
] as const)(
  "a $status game refused for the daily limit says so in a quiet line and disables $button",
  async ({ status, error, button }) => {
    const server = reviewBackend(
      aGameWithoutReview({ analysis_status: status, analysis_error: error }),
      {
        [`POST /games/${REVIEWED_ID}/analysis`]: () =>
          failure(429, "daily_review_limit_reached", "req-start"),
      },
    );
    await openReview();

    click(button);

    await waitFor(() => expect(announced()).toEqual([LIMIT_LINE]));
    expect(screen.getByText(LIMIT_LINE)).toBeDefined();
    expect(document.body.textContent).not.toContain("Request ID");
    expect(
      (screen.getByRole("button", { name: button }) as HTMLButtonElement)
        .disabled,
    ).toBe(true);
    expect(callsTo(server, `GET /games/${REVIEWED_ID}`)).toHaveLength(1);
    expect(screen.queryByRole("alert")?.textContent ?? "").not.toContain(
      "limit",
    );
  },
);

test("a limit reached on the list is already shown on the game page, with its button disabled", async () => {
  const game = aGameWithoutReview();
  const server = fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([aGoal()]),
    "GET /syncs/latest": () => reply(null),
    "GET /games": () => page([game]),
    [`GET /games/${REVIEWED_ID}`]: () => reply(game),
    [`POST /games/${REVIEWED_ID}/analysis`]: () =>
      failure(429, "daily_review_limit_reached"),
  });
  await renderAt("/games", session);
  await screen.findByRole("button", { name: `Review: ${REVIEWED_TITLE}` });
  click(`Review: ${REVIEWED_TITLE}`);
  await waitFor(() => expect(announced()).toEqual([LIMIT_LINE]));

  fireEvent.click(screen.getByRole("link", { name: REVIEWED_TITLE }));

  await screen.findByRole("button", { name: "Review this game" });
  expect(announced()).toEqual([LIMIT_LINE]);
  expect(
    (
      screen.getByRole("button", {
        name: "Review this game",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  expect(callsTo(server, `POST /games/${REVIEWED_ID}/analysis`)).toHaveLength(
    1,
  );
});

test("a review started on the game page shows on the list at once, before the list is read again", async () => {
  const game = aGameWithoutReview();
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let reads = 0;
  fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([aGoal()]),
    "GET /syncs/latest": () => reply(null),
    "GET /games": async () => {
      reads += 1;
      if (reads > 1) await held;
      return page([game]);
    },
    [`GET /games/${REVIEWED_ID}`]: () => reply(game),
    [`POST /games/${REVIEWED_ID}/analysis`]: () =>
      reply({ id: REVIEWED_ID, analysis_status: "queued" }, 202),
  });
  await renderAt("/games", session);
  fireEvent.click(await screen.findByRole("link", { name: REVIEWED_TITLE }));
  await screen.findByRole("button", { name: "Review this game" });
  click("Review this game");
  await screen.findByText("Waiting for review");

  fireEvent.click(
    within(screen.getByRole("main")).getAllByRole("link", { name: "Games" })[0],
  );

  await screen.findByRole("link", { name: REVIEWED_TITLE });
  expect(screen.getByText("Waiting for review")).toBeDefined();
  expect(screen.queryByText("Not reviewed")).toBeNull();
  release();
});

test("a game that is not there says so with a link to the list", async () => {
  const server = reviewBackend(undefined, {
    [`GET /games/${REVIEWED_ID}`]: () => failure(404, "not_found"),
  });
  await openReview();

  expect(
    screen.getByRole("heading", { level: 1, name: "Game not found" }),
  ).toBeDefined();
  expect(document.title).toBe(`Game not found | ${APP_NAME}`);
  expect(
    screen.getByRole("link", { name: "Go to your games" }).getAttribute("href"),
  ).toBe("/games");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(callsTo(server, `GET /games/${REVIEWED_ID}`)).toHaveLength(1);
});

test.each([
  ["not-a-game"],
  ["123"],
  ["00000000-0000-4000-8000-00000000001"],
  ["..%2Faccount%2Fexport"],
  ["00000000-0000-4000-8000-000000000014%2F..%2F..%2Faccount"],
])(
  "an address with %s for an ID says game not found without asking the server",
  async (id) => {
    const server = reviewBackend();
    await openReview(id);

    expect(
      screen.getByRole("heading", { level: 1, name: "Game not found" }),
    ).toBeDefined();
    expect(server.keys().filter((key) => key.includes("/games"))).toEqual([]);
  },
);

test("the link to the original game opens in a new tab without a referrer or an opener", async () => {
  reviewBackend();
  await openReview();

  const link = screen.getByRole("link", { name: /^View on chess\.com/ });
  expect(link.getAttribute("href")).toBe("https://www.chess.com/game/live/14");
  expect(link.getAttribute("target")).toBe("_blank");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  expect(link.textContent).toBe("View on chess.com (opens in a new tab)");
});

test("a Lichess game links to Lichess", async () => {
  reviewBackend(aReviewedGame({ site: "lichess", external_id: "AbCd1234" }));
  await openReview();

  const link = screen.getByRole("link", { name: /^View on Lichess/ });
  expect(link.getAttribute("href")).toBe("https://lichess.org/AbCd1234");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
});

test.each([
  ["chesscom", "live-14/../../account"],
  ["chesscom", "https://evil.example/game/live/14"],
  ["chesscom", "live-14\n"],
  ["chesscom", "javascript:alert(1)"],
  ["chesscom", "AbCd1234"],
  ["lichess", "live-14"],
  ["lichess", "AbCd1234/../x"],
  ["lichess", "//evil.example"],
  ["lichess", ""],
] as const)(
  "a %s game with the stored ID %j gets no link",
  async (site, id) => {
    reviewBackend(aReviewedGame({ site, external_id: id }));
    await openReview();

    expect(screen.queryByRole("link", { name: /^View on/ })).toBeNull();
    expect(document.querySelector("a[target=_blank]")).toBeNull();
  },
);

test("the page sets its own title and moves focus to its heading", async () => {
  reviewBackend();
  await openReview();

  expect(document.activeElement).toBe(
    screen.getByRole("heading", { level: 1, name: REVIEWED_TITLE }),
  );
});

test("a list of games is never asked for while a game is open", async () => {
  const server = reviewBackend(undefined, { "GET /games": () => page([]) });
  await openReview();

  expect(server.keys().filter((key) => key === "GET /games")).toEqual([]);
});
