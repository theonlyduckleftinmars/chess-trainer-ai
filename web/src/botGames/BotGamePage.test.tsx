import { focusManager } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { APP_NAME } from "@/lib/appName";
import { POLL_MS } from "@/lib/polling";
import {
  aBotGame,
  aBotGameWithMoves,
  botGamesBackend,
  openBotGame,
} from "@/test/botGamesServer";
import { failure, reply } from "@/test/fakeServer";
import { OPENING_NOTE } from "./Bots";
import { click, renderAt, session } from "@/test/helpers";
import { announcements, boardLabel, pieceOn, press } from "@/test/reviewDom";
import { prefersReducedMotion } from "@/test/reviewServer";

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  prefersReducedMotion(true);
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

const TITLE = "Your bot lost as White, Rapid, 850 vs 1000, Dec 10";
const waiting = { status: "queued", result: null, ending: null, moves: null };

function advance(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms));
}

function backend(game: ReturnType<typeof aBotGameWithMoves>, overrides = {}) {
  return botGamesBackend([], {
    [`GET /bot-games/${game.id}`]: () => reply(game),
    ...overrides,
  });
}

function currentMove() {
  return document.querySelector("[aria-current=true]")?.textContent ?? null;
}

test("opens a finished game at its start with the board, the result in words, and the moves", async () => {
  const game = aBotGameWithMoves();
  backend(game);
  await openBotGame(game.id);

  expect(screen.getByRole("heading", { level: 1, name: TITLE })).toBeDefined();
  expect(document.title).toBe(`${TITLE} | ${APP_NAME}`);
  expect(boardLabel()).toBe("Chess board. Starting position.");
  expect(pieceOn("f2")).toBe("wP");
  expect(
    within(
      screen.getByRole("heading", { name: "Result" }).parentElement!,
    ).getByText("The goal bot won by checkmate."),
  ).toBeDefined();
  const moves = screen.getByRole("heading", { name: "Moves" }).parentElement!;
  expect(
    within(moves)
      .getAllByRole("button")
      .map((button) => button.textContent),
  ).toEqual(["f3", "e5", "g4", "Qh4#"]);
  expect(screen.queryByText("Better move")).toBeNull();
  const navs = screen.getAllByRole("navigation", { name: "Main" });
  expect(
    screen
      .getAllByRole("link", { name: "Bot games" })
      .filter((link) => !navs.some((nav) => nav.contains(link)))
      .map((link) => link.getAttribute("href")),
  ).toEqual(["/bot-games"]);
});

test("labels the bots honestly: Maia-2 at your rating, a goal bot at your goal, and the colour each plays", async () => {
  const game = aBotGameWithMoves({ your_color: "black", result: "white" });
  backend(game);
  await openBotGame(game.id);

  expect(
    screen.getByText(
      (_, node) =>
        node?.tagName === "P" &&
        node.textContent === "Your bot (Black): a typical 850 player.",
    ),
  ).toBeDefined();
  expect(
    screen.getByText(
      (_, node) =>
        node?.tagName === "P" &&
        node.textContent === "Goal bot (White): a typical 1000 player.",
    ),
  ).toBeDefined();
  expect(
    screen.getByText(
      "Your bot is plain Maia-2 at your rating. It isn't fitted to your games yet.",
    ),
  ).toBeDefined();
  expect(screen.queryByText(/same Maia-2 rating group/)).toBeNull();
});

test.each([
  ["finished", aBotGameWithMoves()],
  ["waiting", aBotGameWithMoves(waiting)],
  [
    "failed",
    aBotGameWithMoves({
      status: "failed",
      error_code: "internal_error",
      result: null,
      ending: null,
      moves: null,
    }),
  ],
])(
  "a %s game always says where the bots' first moves come from, in those words",
  async (_, game) => {
    backend(game);
    await openBotGame(game.id);

    const note = screen.getByText(OPENING_NOTE);
    expect(note.textContent).toBe(
      "Each side's first 5 moves come from named openings in the Lichess list. The bots play from move 6.",
    );
    expect(document.body.textContent).not.toMatch(
      /popular|common|first 10 half-moves|untrained|wasn.t trained/i,
    );
  },
);

test("says so when both bots play like the same Maia-2 rating group", async () => {
  const game = aBotGameWithMoves({ same_group: true });
  backend(game);
  await openBotGame(game.id);

  screen.getByText(
    "Both bots play like the same Maia-2 rating group, so they play alike.",
  );
});

test("a bot fitted to your games is labelled as that, and not as plain Maia-2", async () => {
  const game = aBotGameWithMoves({ your_source: "shadow" });
  backend(game);
  await openBotGame(game.id);

  screen.getByText(
    (_, node) =>
      node?.tagName === "P" &&
      node.textContent === "Your bot (White): fitted to your games.",
  );
  expect(screen.queryByText(/plain Maia-2/)).toBeNull();
});

test("the controls and the arrow keys step through the moves, saying whose move it was", async () => {
  const game = aBotGameWithMoves();
  backend(game);
  await openBotGame(game.id);

  click("Next move");
  expect(boardLabel()).toBe("Chess board. After move 1: your bot played f3.");
  expect(pieceOn("f3")).toBe("wP");
  expect(currentMove()).toBe("f3");

  press("ArrowRight");
  expect(boardLabel()).toBe(
    "Chess board. After move 1: the goal bot played e5.",
  );
  expect(announcements()).toContain("After move 1: the goal bot played e5.");

  click("Go to the end");
  expect(boardLabel()).toBe(
    "Chess board. After move 2: the goal bot played Qh4#.",
  );
  expect(
    (screen.getByRole("button", { name: "Next move" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  press("ArrowRight");
  expect(currentMove()).toBe("Qh4#");

  press("ArrowLeft");
  expect(currentMove()).toBe("g4");
  click("Go to the start");
  expect(boardLabel()).toBe("Chess board. Starting position.");
  press("ArrowLeft");
  expect(boardLabel()).toBe("Chess board. Starting position.");
});

test("clicking a move shows the position after it", async () => {
  const game = aBotGameWithMoves();
  backend(game);
  await openBotGame(game.id);

  fireEvent.click(screen.getByRole("button", { name: "e5" }));

  expect(boardLabel()).toBe(
    "Chess board. After move 1: the goal bot played e5.",
  );
  expect(pieceOn("e5")).toBe("bP");
});

const firstSquare = () =>
  document.querySelector("[data-square]")?.getAttribute("data-square");

test("shows the board from the side your bot plays, and Flip turns it", async () => {
  const black = aBotGameWithMoves({ your_color: "black" });
  backend(black);
  await openBotGame(black.id);

  expect(firstSquare()).toBe("h1");
  click("Flip");
  expect(firstSquare()).toBe("a8");
});

test("a bot playing White sees the board from White's side", async () => {
  const white = aBotGameWithMoves({ your_color: "white" });
  backend(white);
  await openBotGame(white.id);

  expect(firstSquare()).toBe("a8");
});

test("a game that is waiting says so, polls every 3 seconds, and shows the board when it is done", async () => {
  const game = aBotGameWithMoves(waiting);
  let answer: unknown = game;
  const server = botGamesBackend([], {
    [`GET /bot-games/${game.id}`]: () => reply(answer),
  });
  await openBotGame(game.id);
  screen.getByText(
    "Waiting for a turn to play. This page updates when the game is ready.",
  );
  expect(screen.queryByRole("img", { name: /^Chess board/ })).toBeNull();
  expect(announcements()).toContain("Playing this game.");

  answer = { ...game, status: "running" };
  await advance(POLL_MS);
  await screen.findByText("Playing the game. This takes a few seconds.");
  expect(server.count(`GET /bot-games/${game.id}`)).toBe(2);

  answer = aBotGameWithMoves({ id: game.id });
  await advance(POLL_MS);
  await screen.findByRole("img", { name: /^Chess board/ });
  expect(announcements()).toContain("The game is ready.");
  expect(server.count(`GET /bot-games/${game.id}`)).toBe(3);

  await advance(30_000);
  expect(server.count(`GET /bot-games/${game.id}`)).toBe(3);
});

test("a game that failed shows why and no board, and does not poll", async () => {
  const game = aBotGameWithMoves({
    status: "failed",
    error_code: "bot_game_timed_out",
    result: null,
    ending: null,
    moves: null,
  });
  const server = backend(game);
  await openBotGame(game.id);

  expect(screen.getByRole("alert").textContent).toBe(
    "The game failed. The game took too long and was stopped. Delete it and start another.",
  );
  expect(screen.queryByRole("img", { name: /^Chess board/ })).toBeNull();
  await advance(30_000);
  expect(server.count(`GET /bot-games/${game.id}`)).toBe(1);
});

test("a finished game with no moves says it cannot be read, and shows no board", async () => {
  const game = aBotGameWithMoves({ moves: null });
  backend(game);
  await openBotGame(game.id);

  expect(screen.getByRole("alert").textContent).toBe(
    "We couldn't read this game's moves.",
  );
  expect(screen.queryByRole("img", { name: /^Chess board/ })).toBeNull();
});

test("moves that cannot be read are said so and the game shows up to there", async () => {
  const game = aBotGameWithMoves({ moves: ["f2f3", "e7e5", "a1a8"] });
  backend(game);
  await openBotGame(game.id);

  expect(screen.getByRole("alert").textContent).toBe(
    "We couldn't read this game's moves after move 1. Showing the game up to there.",
  );
});

test("a game that is not there shows Bot game not found with a way back", async () => {
  const id = "00000000-0000-4000-8000-00000000dead";
  botGamesBackend([], {
    [`GET /bot-games/${id}`]: () => failure(404, "not_found", "req-404"),
  });
  await openBotGame(id);

  expect(
    screen.getByRole("heading", { level: 1, name: "Bot game not found" }),
  ).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Go to your bot games" })
      .getAttribute("href"),
  ).toBe("/bot-games");
});

test("an address that is not a game ID shows Bot game not found and asks for nothing", async () => {
  const server = botGamesBackend([]);
  await renderAt("/bot-games/not-an-id", session);

  await screen.findByRole("heading", { name: "Bot game not found" });
  expect(server.keys()).toEqual([]);
});

test("a game that cannot be read shows the failure with its request ID and loads on Try again", async () => {
  const game = aBotGameWithMoves();
  let up = false;
  backend(game, {
    [`GET /bot-games/${game.id}`]: () =>
      up ? reply(game) : failure(500, "internal_error", "req-detail"),
  });
  await renderAt(`/bot-games/${game.id}`, session);
  await advance(7000);
  await screen.findByRole("alert");
  expect(screen.getByRole("alert").textContent).toContain(
    "Request ID: req-detail",
  );
  expect(
    screen.getByRole("heading", { level: 1, name: "Bot game" }),
  ).toBeDefined();

  up = true;
  click("Try again");

  await screen.findByRole("heading", { level: 1, name: TITLE });
});

function deleteDialog() {
  return screen.getByRole("dialog", { name: "Delete this bot game?" });
}

test("Delete asks first, says what it does and does not do, and Cancel deletes nothing", async () => {
  const game = aBotGameWithMoves();
  const server = backend(game);
  await openBotGame(game.id);

  click("Delete game");

  const dialog = deleteDialog();
  expect(dialog.textContent).toContain("This removes the game from your list.");
  expect(dialog.textContent).toContain("give back one of today's 5 bot games");
  fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(server.count(`DELETE /bot-games/${game.id}`)).toBe(0);
});

test("confirming deletes the game, returns to the list, and the list no longer shows it", async () => {
  const game = aBotGameWithMoves();
  const other = aBotGame();
  let list: unknown[] = [game, other];
  const server = botGamesBackend([], {
    "GET /bot-games": () => reply(list),
    [`GET /bot-games/${game.id}`]: () => reply(game),
    [`DELETE /bot-games/${game.id}`]: () => {
      list = [other];
      return reply(null);
    },
  });
  const router = await openBotGame(game.id);

  click("Delete game");
  fireEvent.click(
    within(deleteDialog()).getByRole("button", { name: "Delete" }),
  );

  await screen.findByRole("heading", { level: 1, name: "Bot games" });
  expect(router.state.location.pathname).toBe("/bot-games");
  expect(server.count(`DELETE /bot-games/${game.id}`)).toBe(1);
  await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(1));
  expect(server.count(`GET /bot-games/${game.id}`)).toBe(1);
});

test("a delete that fails keeps the dialog open with the reason, and Cancel clears it", async () => {
  const game = aBotGameWithMoves();
  backend(game, {
    [`DELETE /bot-games/${game.id}`]: () =>
      failure(503, "service_unavailable", "req-del"),
  });
  await openBotGame(game.id);

  click("Delete game");
  fireEvent.click(
    within(deleteDialog()).getByRole("button", { name: "Delete" }),
  );

  const alert = await within(deleteDialog()).findByRole("alert");
  expect(alert.textContent).toContain("The service is unavailable.");
  expect(alert.textContent).toContain("Request ID: req-del");
  fireEvent.click(
    within(deleteDialog()).getByRole("button", { name: "Cancel" }),
  );
  click("Delete game");
  expect(within(deleteDialog()).queryByRole("alert")).toBeNull();
});

test("the back link in the page is not marked as the current page", async () => {
  const game = aBotGameWithMoves();
  backend(game);
  await openBotGame(game.id);

  const link = within(screen.getByRole("main")).getByRole("link", {
    name: "Bot games",
  });
  expect(link.getAttribute("href")).toBe("/bot-games");
  expect(link.hasAttribute("aria-current")).toBe(false);
  expect(link.hasAttribute("data-status")).toBe(false);
});
