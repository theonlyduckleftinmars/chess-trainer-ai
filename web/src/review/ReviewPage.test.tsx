import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { reply } from "@/test/fakeServer";
import { click } from "@/test/helpers";
import {
  announcements,
  arrowSquares,
  board,
  boardLabel,
  currentMove,
  FIRST_MISTAKE,
  flagRows,
  markedSquares,
  openRows,
  panel,
  pieceOn,
  press,
  showMistake,
} from "@/test/reviewDom";
import {
  aReviewedGame,
  openReview,
  prefersReducedMotion,
  REVIEWED_ID,
  REVIEWED_TITLE,
  reviewBackend,
} from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";
import { lineText } from "@/test/lineText";
import { APP_NAME } from "@/lib/appName";

test("opens a reviewed game on its first mistake, with the played move marked and the better move drawn", async () => {
  reviewBackend();
  await openReview();

  expect(
    screen.getByRole("heading", { level: 1, name: REVIEWED_TITLE }),
  ).toBeDefined();
  expect(document.title).toBe(`${REVIEWED_TITLE} | ${APP_NAME}`);
  expect(
    screen.getByText(
      lineText("Judged against your goal of 1700 in chess.com Blitz"),
    ),
  ).toBeDefined();
  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
  expect(pieceOn("c3")).toBe("wN");
  expect(pieceOn("d5")).toBeNull();
  expect(markedSquares().sort()).toEqual(["c3", "d5"]);
  expect(arrowSquares()).toEqual(["d2-d4"]);
  expect(currentMove()).toBe("h6");
  expect(announcements()).toEqual([FIRST_MISTAKE]);
});

test("lists every flagged move as a row with its severity, move and chances, and opens the first with its explanation, the chances before and after, and the better move", async () => {
  reviewBackend();
  await openReview();

  const mistakes = panel();
  expect(
    screen.getByRole("heading", { level: 2, name: "Moves to look at" }),
  ).toBeDefined();
  expect(mistakes.getByText("flagged").textContent).toBe("5 flagged");
  expect(flagRows().map((row) => row.textContent)).toEqual([
    "?!Inaccuracy5. Nd560% \u2192 52%\u2212",
    "?Mistake8. c459% \u2192 46%+",
    "?!Inaccuracy9. Ba460% \u2192 53%+",
    "?!Inaccuracy10. O-O57% \u2192 52%+",
    "??Blunder15. Nxc674% \u2192 50%+",
  ]);
  expect(openRows()).toEqual(["?!Inaccuracy5. Nd560% \u2192 52%\u2212"]);
  expect(flagRows()[0].getAttribute("aria-expanded")).toBe("true");
  const region = within(
    screen.getByRole("region", { name: /^Inaccuracy5\. Nd5/ }),
  );
  expect(
    region.getByText(
      "This move made your position worse. Your opponent's best reply is Nxd5.",
    ),
  ).toBeDefined();
  expect(region.getByText("Your winning chance")).toBeDefined();
  expect(region.getByText("60% \u2192 52%")).toBeDefined();
  expect(region.getByText("5. d4")).toBeDefined();
  expect(region.getByText(/^Better was/).textContent).toBe("Better was 5. d4.");
});

test("shows the explanation as plain text, never as markup", async () => {
  const text = "<b>bold</b> <img src=x onerror=alert(1)> Better was d4.";
  const game = aReviewedGame({
    flagged: [{ ...reviewedGame.flagged[0], explanation: text }],
  });
  reviewBackend(game);
  await openReview();

  expect(
    panel().getByText("<b>bold</b> <img src=x onerror=alert(1)>"),
  ).toBeDefined();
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
  expect(openRows()).toEqual(["?!Inaccuracy5. Nd560% \u2192 52%\u2212"]);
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

test("a move picked in the list shows the position after it, and every row waits shut for its mistake", async () => {
  reviewBackend();
  await openReview();

  click("Nf3");

  expect(boardLabel()).toBe("Chess board. After move 2: you played Nf3.");
  expect(pieceOn("f3")).toBe("wN");
  expect(currentMove()).toBe("Nf3");
  expect(markedSquares()).toEqual([]);
  expect(openRows()).toEqual([]);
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

test("a row opens its mistake on the board, closes the one that was open, and a second press shuts it without moving the board", async () => {
  reviewBackend();
  await openReview();

  showMistake(1);

  expect(openRows()).toEqual(["?Mistake8. c459% \u2192 46%\u2212"]);
  expect(panel().getByText("8. h4")).toBeDefined();
  expect(boardLabel()).toContain("Your next move, c4, was a mistake.");
  expect(markedSquares().sort()).toEqual(["c2", "c4"]);
  expect(arrowSquares()).toEqual(["h2-h4"]);

  showMistake(4);

  expect(openRows()).toEqual(["??Blunder15. Nxc674% \u2192 50%\u2212"]);
  expect(boardLabel()).toContain("Your next move, Nxc6, was a blunder.");

  showMistake(4);

  expect(openRows()).toEqual([]);
  expect(flagRows()[4].getAttribute("aria-expanded")).toBe("false");
  expect(boardLabel()).toContain("Your next move, Nxc6, was a blunder.");

  showMistake(4);

  expect(openRows()).toEqual(["??Blunder15. Nxc674% \u2192 50%\u2212"]);
});

test("stepping the board opens the row of the latest flagged move, and brings back a row that was shut", async () => {
  reviewBackend();
  await openReview();
  showMistake(0);
  expect(openRows()).toEqual([]);

  click("Next move");

  expect(openRows()).toEqual(["?!Inaccuracy5. Nd560% \u2192 52%\u2212"]);
  click("Go to the start");
  expect(openRows()).toEqual([]);
});

test("a mistake that was castling marks the king's squares", async () => {
  reviewBackend();
  await openReview();

  showMistake(3);

  expect(openRows()).toEqual(["?!Inaccuracy10. O-O57% \u2192 52%\u2212"]);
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
  expect(openRows()).toEqual(["??Blunder15. Nxc674% \u2192 50%\u2212"]);

  click("Go to the start");
  expect(boardLabel()).toBe("Chess board. Starting position.");
  expect(pieceOn("e2")).toBe("wP");
  expect(currentMove()).toBeNull();
  expect(
    (screen.getByRole("button", { name: "Previous move" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  expect(openRows()).toEqual([]);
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
        llm_explanation: null,
        human_moves: null,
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
  expect(openRows()).toEqual(["?Mistake1... e548% \u2192 40%\u2212"]);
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

test("the arrow keys do nothing while focus is on a row of the moves to look at", async () => {
  reviewBackend();
  await openReview();

  fireEvent.keyDown(flagRows()[1], { key: "ArrowRight" });
  fireEvent.keyDown(flagRows()[1], { key: "ArrowLeft" });

  expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`);
});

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
  showMistake(0);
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

test("the position and the flip of one game do not carry over to another game", async () => {
  const other = aReviewedGame({ id: "00000000-0000-4000-8000-0000000000ff" });
  reviewBackend(reviewedGame, {
    [`GET /games/${other.id}`]: () => reply(other),
  });
  const router = await openReview();
  await router.navigate({ to: "/games/$gameId", params: { gameId: other.id } });
  await waitFor(() =>
    expect(window.location.pathname).toBe(`/games/${other.id}`),
  );
  await screen.findByRole("img", { name: /^Chess board\./ });
  click("Go to the start");
  click("Flip");
  const firstSquare = () =>
    document.querySelector<HTMLElement>("[data-square]")?.dataset.square;
  expect(firstSquare()).toBe("h1");

  await router.navigate({
    to: "/games/$gameId",
    params: { gameId: REVIEWED_ID },
  });

  await waitFor(() =>
    expect(boardLabel()).toBe(`Chess board. ${FIRST_MISTAKE}`),
  );
  expect(firstSquare()).toBe("a8");
});

test("the back link in the page is not marked as the current page", async () => {
  reviewBackend();
  await openReview();

  const link = within(screen.getByRole("main")).getByRole("link", {
    name: "Games",
  });
  expect(link.getAttribute("href")).toBe("/games");
  expect(link.hasAttribute("aria-current")).toBe(false);
  expect(link.hasAttribute("data-status")).toBe(false);
});
