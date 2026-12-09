import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { failure, page, reply } from "@/test/fakeServer";
import { click } from "@/test/helpers";
import {
  aGameWithoutReview,
  aReviewedGame,
  callsTo,
  openReview,
  prefersReducedMotion,
  REVIEWED_ID,
  REVIEWED_TITLE,
  reviewBackend,
} from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";

const FIRST_MISTAKE =
  "After move 4: your opponent played h6. Your next move, Nd5, was an inaccuracy.";

function board() {
  return screen.getByRole("img", { name: /^Chess board\./ });
}

function boardLabel() {
  return board().getAttribute("aria-label");
}

function pieceOn(square: string) {
  return (
    document
      .querySelector(`[data-piece][id$="-${square}"]`)
      ?.getAttribute("data-piece") ?? null
  );
}

function markedSquares() {
  return [...document.querySelectorAll<HTMLElement>("[data-square]")]
    .filter((square) => square.querySelector<HTMLElement>("[style*=inset]"))
    .map((square) => square.dataset.square);
}

function arrowSquares() {
  return [...document.querySelectorAll("marker")].map((marker) =>
    marker.id.replace("chessboard-arrowhead-0-", ""),
  );
}

function panel() {
  return within(screen.getByRole("region", { name: /^Your mistakes/ }));
}

function currentMove() {
  return document.querySelector("[aria-current=true]")?.textContent ?? null;
}

function announcements() {
  return screen
    .getAllByRole("status")
    .filter((node) => !node.id.startsWith("DndLiveRegion"))
    .map((node) => node.textContent)
    .filter(Boolean);
}

function press(key: string, init: KeyboardEventInit = {}) {
  fireEvent.keyDown(document.body, { key, ...init });
}

test("opens a reviewed game on its first mistake, with the played move marked and the better move drawn", async () => {
  reviewBackend();
  await openReview();

  expect(
    screen.getByRole("heading", { level: 1, name: REVIEWED_TITLE }),
  ).toBeDefined();
  expect(document.title).toBe(`${REVIEWED_TITLE} | Chess Coach`);
  expect(screen.getByText("Judged against your goal of 1700")).toBeDefined();
  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
  expect(pieceOn("c3")).toBe("wN");
  expect(pieceOn("d5")).toBeNull();
  expect(markedSquares().sort()).toEqual(["c3", "d5"]);
  expect(arrowSquares()).toEqual(["d2-d4"]);
  expect(currentMove()).toBe("h6");
  expect(announcements()).toEqual([FIRST_MISTAKE]);
});

test("shows the mistake with its move, severity, explanation exactly as it came, and the chances before and after", async () => {
  reviewBackend();
  await openReview();

  const mistakes = panel();
  expect(
    mistakes.getByRole("heading", { name: "Your mistakes (5)" }),
  ).toBeDefined();
  expect(mistakes.getByText("1 of 5")).toBeDefined();
  expect(mistakes.getByText("Move 5: you played Nd5")).toBeDefined();
  expect(mistakes.getByText("Inaccuracy")).toBeDefined();
  expect(mistakes.getByText(reviewedGame.flagged[0].explanation)).toBeDefined();
  expect(mistakes.getByText("Winning chances: 60% to 52%")).toBeDefined();
  expect(mistakes.queryByText(/^Better was/)).toBeNull();
});

test("shows the explanation as plain text, never as markup", async () => {
  const text = "<b>bold</b> <img src=x onerror=alert(1)> Better was d4.";
  const game = aReviewedGame({
    flagged: [{ ...reviewedGame.flagged[0], explanation: text }],
  });
  reviewBackend(game);
  await openReview();

  expect(panel().getByText(text)).toBeDefined();
  expect(document.querySelector("img[src=x]")).toBeNull();
});

test("Next plays the move: the position after it, nothing marked, and the mistake still shown", async () => {
  reviewBackend();
  await openReview();

  click("Next move");

  expect(boardLabel()).toBe("Chess board. After move 5: you played Nd5.");
  expect(pieceOn("d5")).toBe("wN");
  expect(pieceOn("c3")).toBeNull();
  expect(markedSquares()).toEqual([]);
  expect(arrowSquares()).toEqual([]);
  expect(currentMove()).toBe("Nd5?! Inaccuracy");
  expect(panel().getByText("Move 5: you played Nd5")).toBeDefined();
  expect(panel().getByText("1 of 5")).toBeDefined();
});

test("with animations on, the pieces settle on the new position once they have moved", async () => {
  reviewBackend();
  await openReview();
  prefersReducedMotion(false);

  click("Next move");

  expect(boardLabel()).toBe("Chess board. After move 5: you played Nd5.");
  await waitFor(() => expect(pieceOn("d5")).toBe("wN"));
  expect(pieceOn("c3")).toBeNull();
});

test("Previous goes back to the position before the move, with the mistake marked again", async () => {
  reviewBackend();
  await openReview();
  click("Next move");

  click("Previous move");

  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
  expect(markedSquares().sort()).toEqual(["c3", "d5"]);
  expect(arrowSquares()).toEqual(["d2-d4"]);
});

test("a move picked in the list shows the position after it, and the panel waits for the next mistake", async () => {
  reviewBackend();
  await openReview();

  click("Nf3");

  expect(boardLabel()).toBe("Chess board. After move 2: you played Nf3.");
  expect(pieceOn("f3")).toBe("wN");
  expect(currentMove()).toBe("Nf3");
  expect(markedSquares()).toEqual([]);
  expect(panel().getByText("0 of 5")).toBeDefined();
  expect(
    panel().getByText("Use the arrows to see your mistakes."),
  ).toBeDefined();
  expect(announcements()).toEqual(["After move 2: you played Nf3."]);
});

test("marks the moves that were mistakes in the list with a sign and a word", async () => {
  reviewBackend();
  await openReview();

  const list = within(screen.getByRole("region", { name: "Moves" }));
  expect(list.getByRole("button", { name: /^Nd5/ }).textContent).toBe(
    "Nd5?! Inaccuracy",
  );
  expect(list.getByRole("button", { name: /^c4/ }).textContent).toBe(
    "c4? Mistake",
  );
  expect(list.getByRole("button", { name: /^Nxc6/ }).textContent).toBe(
    "Nxc6?? Blunder",
  );
  expect(list.getByRole("button", { name: "e5" }).textContent).toBe("e5");
});

test("the mistake buttons go to the next and the previous mistake, and stop at the ends", async () => {
  reviewBackend();
  await openReview();
  const previous = () =>
    screen.getByRole("button", {
      name: "Previous mistake",
    }) as HTMLButtonElement;
  const next = () =>
    screen.getByRole("button", { name: "Next mistake" }) as HTMLButtonElement;
  expect(previous().disabled).toBe(true);

  click("Next mistake");

  expect(panel().getByText("2 of 5")).toBeDefined();
  expect(panel().getByText("Move 8: you played c4")).toBeDefined();
  expect(panel().getByText("Mistake")).toBeDefined();
  expect(boardLabel()).toContain("Your next move, c4, was a mistake.");
  expect(markedSquares().sort()).toEqual(["c2", "c4"]);
  expect(arrowSquares()).toEqual(["h2-h4"]);

  for (let index = 0; index < 3; index++) click("Next mistake");

  expect(panel().getByText("5 of 5")).toBeDefined();
  expect(panel().getByText("Move 15: you played Nxc6")).toBeDefined();
  expect(panel().getByText("Blunder")).toBeDefined();
  expect(next().disabled).toBe(true);
  click("Previous mistake");
  expect(panel().getByText("4 of 5")).toBeDefined();
  expect(previous().disabled).toBe(false);
});

test("a mistake that was castling marks the king's squares", async () => {
  reviewBackend();
  await openReview();

  for (let index = 0; index < 3; index++) click("Next mistake");

  expect(panel().getByText("Move 10: you played O-O")).toBeDefined();
  expect(markedSquares().sort()).toEqual(["e1", "g1"]);
  expect(arrowSquares()).toEqual(["f3-d4"]);
});

test("the first and last buttons go to the starting position and the final one, and are disabled there", async () => {
  reviewBackend();
  await openReview();

  click("Go to the end");
  expect(boardLabel()).toBe("Chess board. After move 35: you played Qexg6#.");
  expect(pieceOn("g6")).toBe("wQ");
  expect(
    (screen.getByRole("button", { name: "Next move" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  expect(
    (screen.getByRole("button", { name: "Go to the end" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  expect(panel().getByText("5 of 5")).toBeDefined();

  click("Go to the start");
  expect(boardLabel()).toBe("Chess board. Starting position.");
  expect(pieceOn("e2")).toBe("wP");
  expect(currentMove()).toBeNull();
  expect(
    (screen.getByRole("button", { name: "Previous move" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  expect(panel().getByText("0 of 5")).toBeDefined();
});

test("Flip turns the board around and flips it back, starting from the player's side", async () => {
  reviewBackend();
  await openReview();
  const ranks = () =>
    [...document.querySelectorAll<HTMLElement>("[data-square]")]
      .slice(0, 8)
      .map((square) => square.dataset.square);
  expect(ranks()[0]).toBe("a8");

  click("Flip");
  expect(ranks()[0]).toBe("h1");
  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);

  click("Flip");
  expect(ranks()[0]).toBe("a8");
});

test("a Black player's board starts from Black's side and the mistake is on the position after White's move", async () => {
  const game = aReviewedGame({
    user_color: "black",
    result: "loss",
    moves: ["e2e4", "e7e5", "g1f3", "b8c6"],
    win_chances: [50, 52, 40, 41, 39],
    counts: { inaccuracy: 0, mistake: 1, blunder: 0 },
    flagged: [
      {
        half_move: 2,
        move: "e7e5",
        best_move: "g8f6",
        severity: "mistake",
        chance_before: 48,
        chance_after: 40,
        explanation: "This move made your position worse.",
      },
    ],
  });
  reviewBackend(game);
  await openReview();

  const first = document.querySelector<HTMLElement>("[data-square]");
  expect(first?.dataset.square).toBe("h1");
  expect(boardLabel()).toBe(
    "Chess board. After move 1: your opponent played e4. Your next move, e5, was a mistake.",
  );
  expect(markedSquares().sort()).toEqual(["e5", "e7"]);
  expect(arrowSquares()).toEqual(["g8-f6"]);
  expect(panel().getByText("Move 1: you played e5")).toBeDefined();
});

test("the arrow keys step through the positions", async () => {
  reviewBackend();
  await openReview();

  press("ArrowRight");
  expect(boardLabel()).toContain("After move 5: you played Nd5.");
  press("ArrowRight");
  expect(boardLabel()).toContain("After move 5: your opponent played a6.");
  press("ArrowLeft");
  press("ArrowLeft");
  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
});

test("the arrow keys stop at the first and the last position", async () => {
  reviewBackend();
  await openReview();
  click("Go to the start");

  press("ArrowLeft");
  expect(boardLabel()).toBe("Chess board. Starting position.");

  click("Go to the end");
  press("ArrowRight");
  expect(boardLabel()).toBe("Chess board. After move 35: you played Qexg6#.");
});

test.each([
  ["Control", { ctrlKey: true }],
  ["Alt", { altKey: true }],
  ["Meta", { metaKey: true }],
  ["Shift", { shiftKey: true }],
])("the arrow keys do nothing with %s held", async (_, modifier) => {
  reviewBackend();
  await openReview();

  press("ArrowRight", modifier);
  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
  press("ArrowLeft", modifier);
  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
});

test.each(["input", "textarea", "select"])(
  "the arrow keys do nothing while focus is in a %s",
  async (tag) => {
    reviewBackend();
    await openReview();
    const field = document.body.appendChild(document.createElement(tag));
    field.focus();

    fireEvent.keyDown(field, { key: "ArrowRight" });

    expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
    field.remove();
    press("ArrowRight");
    expect(boardLabel()).toContain("After move 5: you played Nd5.");
  },
);

test("other keys do nothing", async () => {
  reviewBackend();
  await openReview();

  press("ArrowUp");
  press("ArrowDown");
  press("a");

  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
});

test("each change of position is announced once, with the move", async () => {
  reviewBackend();
  await openReview();

  click("Next move");
  expect(announcements()).toEqual(["After move 5: you played Nd5."]);
  press("ArrowRight");
  expect(announcements()).toEqual(["After move 5: your opponent played a6."]);
  click("Go to the start");
  expect(announcements()).toEqual(["Starting position."]);
  click("Next mistake");
  expect(announcements()).toEqual([FIRST_MISTAKE]);
});

test("the board is inert, so none of its pieces can be focused, and it is one named image", async () => {
  reviewBackend();
  await openReview();

  const wrapper = board().firstElementChild;
  expect(wrapper?.hasAttribute("inert")).toBe(true);
  expect(wrapper?.querySelectorAll("[data-piece]")).toHaveLength(32);
  expect(
    screen.queryByRole("button", { name: /Chess board|piece/i }),
  ).toBeNull();
});

test("a game with no mistakes says so, still shows the graph, and opens on the first move", async () => {
  reviewBackend(
    aReviewedGame({
      flagged: [],
      counts: { inaccuracy: 0, mistake: 0, blunder: 0 },
    }),
  );
  await openReview();

  expect(screen.getByText("No mistakes at your goal level")).toBeDefined();
  expect(screen.queryByRole("region", { name: /^Your mistakes/ })).toBeNull();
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

  click("Next move");
  expect(panel().getByText("1 of 3")).toBeDefined();
  click("Next move");
  expect(panel().getByText("2 of 3")).toBeDefined();
  expect(boardLabel()).toContain("Your next move, Ba4, was a blunder.");
  expect(markedSquares().sort()).toEqual(["a4", "b5"]);
  click("Previous mistake");
  expect(panel().getByText("1 of 3")).toBeDefined();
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
  expect(panel().getByText("1 of 5")).toBeDefined();
});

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
    screen.getByRole("heading", { name: "Your mistakes (1)" }),
  ).toBeDefined();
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
    expect(screen.queryByRole("region", { name: /^Your mistakes/ })).toBeNull();
    expect(screen.queryByText("Winning chances")).toBeNull();
    expect(screen.queryByRole("img", { name: /winning chances/i })).toBeNull();
    expect(boardLabel()).toBe("Chess board. After move 1: you played e4.");
    expect(
      within(screen.getByRole("region", { name: "Moves" })).getAllByRole(
        "button",
      ),
    ).toHaveLength(69);
  },
);

test.each([["queued"], ["running"]] as const)(
  "a game that is %s says it is being reviewed and offers no button",
  async (status) => {
    reviewBackend(aGameWithoutReview({ analysis_status: status }));
    await openReview();

    expect(
      screen.getByText("Reviewing... this takes a minute or two."),
    ).toBeDefined();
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

  await screen.findByText("Reviewing... this takes a minute or two.");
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

  await screen.findByText("Reviewing... this takes a minute or two.");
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

  fireEvent.click(button);
  await waitFor(() =>
    expect((button as HTMLButtonElement).disabled).toBe(true),
  );
  fireEvent.click(button);
  release();

  await screen.findByText("Reviewing... this takes a minute or two.");
  expect(callsTo(server, `POST /games/${REVIEWED_ID}/analysis`)).toHaveLength(
    1,
  );
});

test.each([
  [
    429,
    "daily_review_limit_reached",
    "You've reached today's review limit. Reviews start again tomorrow (UTC).",
  ],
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
    const reloads = code === "daily_review_limit_reached" ? 1 : 2;
    await waitFor(() =>
      expect(callsTo(server, `GET /games/${REVIEWED_ID}`)).toHaveLength(
        reloads,
      ),
    );
  },
);

test("a game that is not there says so with a link to the list", async () => {
  const server = reviewBackend(undefined, {
    [`GET /games/${REVIEWED_ID}`]: () => failure(404, "not_found"),
  });
  await openReview();

  expect(
    screen.getByRole("heading", { level: 1, name: "Game not found" }),
  ).toBeDefined();
  expect(document.title).toBe("Game not found | Chess Coach");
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
