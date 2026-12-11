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
import { aBotGame, botGamesBackend, openBotGames } from "@/test/botGamesServer";
import { aGoal, failure, reply } from "@/test/fakeServer";
import { click, renderAt, session } from "@/test/helpers";

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  focusManager.setFocused(undefined);
  vi.useRealTimers();
});

const waiting = { status: "queued", result: null, ending: null };
const playing = { status: "running", result: null, ending: null };

function advance(ms: number) {
  return act(() => vi.advanceTimersByTimeAsync(ms));
}

function rows() {
  return screen
    .getAllByRole("listitem")
    .map((row) => row.textContent?.replace(/\s+/g, " ").trim());
}

function statuses() {
  return screen
    .getAllByRole("status")
    .filter((node) => !node.id.startsWith("DndLiveRegion"))
    .map((node) => node.textContent)
    .filter(Boolean);
}

const startButton = () =>
  screen.getByRole("button", { name: /^Start a bot game|^Starting/ });

test("shows the page with its title, what a bot game is, and the honest label for your bot", async () => {
  botGamesBackend([]);
  await openBotGames();

  expect(
    screen.getByRole("heading", { level: 1, name: "Bot games" }),
  ).toBeDefined();
  expect(document.title).toBe(`Bot games | ${APP_NAME}`);
  expect(screen.getByText(/You don.t move any pieces/)).toBeDefined();
  expect(
    screen.getByText(
      /your bot is Maia-2 playing like a typical player at your current rating/,
    ),
  ).toBeDefined();
});

test("shows a loading line, then the form and the list", async () => {
  let release!: () => void;
  const held = new Promise<void>((done) => (release = done));
  botGamesBackend([aBotGame()], {
    "GET /bot-games": async () => {
      await held;
      return reply([aBotGame()]);
    },
  });
  const rendered = renderAt("/bot-games", session);
  await screen.findByText("Loading your bot games...");
  expect(screen.queryByRole("button", { name: "Start a bot game" })).toBeNull();

  release();
  await rendered;
  await screen.findByRole("button", { name: "Start a bot game" });
  expect(screen.queryByText(/^Loading/)).toBeNull();
});

test("the form offers your goals and a colour, and starts nothing by itself", async () => {
  const server = botGamesBackend([]);
  await openBotGames();

  const goal = screen.getByLabelText("Goal") as HTMLSelectElement;
  expect(Array.from(goal.options).map((option) => option.textContent)).toEqual([
    "chess.com Rapid: 850 to 1000",
  ]);
  const colour = screen.getByLabelText("Your bot plays") as HTMLSelectElement;
  expect(
    Array.from(colour.options).map((option) => option.textContent),
  ).toEqual(["White", "Black"]);
  expect(server.count("POST /bot-games")).toBe(0);
});

test("lists the games with their outcome from your bot's side, in words", async () => {
  botGamesBackend([
    aBotGame({ your_color: "white", result: "white" }),
    aBotGame({ your_color: "white", result: "black" }),
    aBotGame({ result: "draw", ending: "repetition" }),
    aBotGame({ result: "draw", ending: "fifty_moves" }),
    aBotGame({ result: "draw", ending: "move_cap" }),
  ]);
  await openBotGames();

  const found = rows();
  const expected = [
    ["Won", "Your bot won by checkmate."],
    ["Lost", "The goal bot won by checkmate."],
    ["Draw", "Draw because the same position came up five times."],
    ["Draw", "Draw after 75 moves without a capture or a pawn move."],
    ["Draw", "Draw at the move cap of 300 half-moves."],
  ];
  expect(found).toHaveLength(expected.length);
  expected.forEach(([badge, text], index) => {
    expect(found[index]?.startsWith(badge)).toBe(true);
    expect(found[index]?.endsWith(`Dec 10${text}`)).toBe(true);
  });
  expect(
    screen.getByRole("link", {
      name: "Your bot lost as White, Rapid, 850 vs 1000, Dec 10",
    }),
  ).toBeDefined();
  const [first] = screen.getAllByRole("link", { name: /bot won as White/ });
  expect(first.getAttribute("href")).toMatch(/^\/bot-games\/0{8}-/);
  expect(first.textContent).toContain(
    "Your bot won as White, Rapid, 850 vs 1000, Dec 10",
  );
});

test("says there are no games yet", async () => {
  botGamesBackend([]);
  await openBotGames();

  expect(screen.getByText("No bot games yet.")).toBeDefined();
  expect(screen.queryByRole("list")).toBeNull();
});

test("without a goal there is no form, only a way to set one", async () => {
  botGamesBackend([], { "GET /goals": () => reply([]) });
  await openBotGames();

  expect(screen.queryByRole("button", { name: "Start a bot game" })).toBeNull();
  expect(screen.getByText(/Set a rating goal first/)).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Set a goal" }).getAttribute("href"),
  ).toBe("/settings");
});

test("starts a game with the goal's site and time control and the colour chosen, and shows it waiting", async () => {
  const mine = aBotGame({ ...waiting, your_color: "black" });
  const server = botGamesBackend([aBotGame()], {
    "GET /goals": () =>
      reply([
        aGoal(),
        aGoal({ site: "lichess", time_class: "blitz", goal_rating: 1700 }),
      ]),
    "POST /bot-games": () => reply(mine, 202),
  });
  await openBotGames();

  fireEvent.change(screen.getByLabelText("Goal"), {
    target: { value: "lichess/blitz" },
  });
  fireEvent.change(screen.getByLabelText("Your bot plays"), {
    target: { value: "black" },
  });
  click("Start a bot game");

  await screen.findByText("Waiting for a turn to play");
  expect(
    server.calls.find((call) => call.key === "POST /bot-games")?.body,
  ).toEqual({
    site: "lichess",
    time_class: "blitz",
    your_color: "black",
  });
  expect(rows()[0]).toContain("Queued");
  expect(rows()).toHaveLength(2);
  expect(statuses()).toContain("Playing your bot game.");
});

test("the start button is disabled while the request is in flight, so a second press cannot cost another game", async () => {
  let release!: () => void;
  const held = new Promise<void>((done) => (release = done));
  const server = botGamesBackend([], {
    "POST /bot-games": async () => {
      await held;
      return reply(aBotGame(waiting), 202);
    },
  });
  await openBotGames();

  click("Start a bot game");
  await waitFor(() =>
    expect(startButton().hasAttribute("disabled")).toBe(true),
  );
  expect(startButton().textContent).toBe("Starting...");
  fireEvent.click(startButton());
  fireEvent.submit(startButton().closest("form") as HTMLFormElement);
  await advance(100);
  expect(server.count("POST /bot-games")).toBe(1);

  release();
  await screen.findByText("Waiting for a turn to play");
  expect(server.count("POST /bot-games")).toBe(1);
});

test("a game that is waiting or playing holds the start button and says why", async () => {
  botGamesBackend([aBotGame(playing)]);
  await openBotGames();

  expect(
    (
      screen.getByRole("button", {
        name: "Start a bot game",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  expect(statuses()).toContain(
    "A bot game is already waiting or being played. Wait for it to finish.",
  );
  screen.getByText("Playing. This takes a few seconds");
});

test("a form submitted while a game is playing starts nothing", async () => {
  const server = botGamesBackend([aBotGame(playing)]);
  await openBotGames();

  fireEvent.submit(
    screen.getByRole("button", { name: "Start a bot game" }).closest("form")!,
  );
  await advance(100);

  expect(server.count("POST /bot-games")).toBe(0);
});

test("polls every 3 seconds while a game is waiting or playing, shows the result when it is done, and stops", async () => {
  const game = aBotGame(waiting);
  let answer: unknown[] = [game];
  const server = botGamesBackend([], { "GET /bot-games": () => reply(answer) });
  await openBotGames();
  screen.getByText("Waiting for a turn to play");
  expect(server.count("GET /bot-games")).toBe(1);

  answer = [{ ...game, status: "running" }];
  await advance(POLL_MS);
  await screen.findByText("Playing. This takes a few seconds");
  expect(server.count("GET /bot-games")).toBe(2);

  answer = [{ ...game, status: "done", result: "white", ending: "checkmate" }];
  await advance(POLL_MS);
  await screen.findByText("Your bot won by checkmate.");
  expect(statuses()).toContain("Your bot game finished.");
  expect(
    (
      screen.getByRole("button", {
        name: "Start a bot game",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(false);
  const asked = server.count("GET /bot-games");

  await advance(30_000);
  expect(server.count("GET /bot-games")).toBe(asked);
});

test("does not poll when no game is waiting or playing", async () => {
  const server = botGamesBackend([
    aBotGame(),
    aBotGame({
      status: "failed",
      error_code: "internal_error",
      result: null,
      ending: null,
    }),
  ]);
  await openBotGames();

  await advance(30_000);

  expect(server.count("GET /bot-games")).toBe(1);
});

test("a game that failed says so and what to do, and one that timed out says it took too long", async () => {
  botGamesBackend([
    aBotGame({
      status: "failed",
      error_code: "bot_game_timed_out",
      result: null,
      ending: null,
    }),
    aBotGame({
      status: "failed",
      error_code: "internal_error",
      result: null,
      ending: null,
    }),
    aBotGame({
      status: "failed",
      error_code: "queue_unavailable",
      result: null,
      ending: null,
    }),
    aBotGame({
      status: "failed",
      error_code: null,
      result: null,
      ending: null,
    }),
  ]);
  await openBotGames();

  const text = rows().join("|");
  expect(text).toContain(
    "Failed. The game took too long and was stopped. Delete it and start another.",
  );
  expect(text).toContain(
    "Failed. Something went wrong on our side. Try again later.",
  );
  expect(text).toContain(
    "Failed. We couldn't start the game. Try again in a minute.",
  );
  expect(text).toContain(
    "Failed. Something went wrong. Check your connection and try again.",
  );
});

test("the daily limit holds the start button, says so, and a second press sends nothing", async () => {
  const server = botGamesBackend([], {
    "POST /bot-games": () =>
      failure(429, "daily_bot_game_limit_reached", "req-limit"),
  });
  await openBotGames();

  click("Start a bot game");

  await waitFor(() =>
    expect(statuses()).toContain(
      "You've reached today's limit of 5 bot games. They start again tomorrow (UTC).",
    ),
  );
  const button = screen.getByRole("button", {
    name: "Start a bot game",
  }) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  expect(screen.queryByRole("alert")).toBeNull();
  fireEvent.click(button);
  expect(server.count("POST /bot-games")).toBe(1);
});

test("a game already running (409) shows the running game and holds the button", async () => {
  let list: unknown[] = [];
  const server = botGamesBackend([], {
    "GET /bot-games": () => reply(list),
    "POST /bot-games": () => {
      list = [aBotGame(playing)];
      return failure(409, "bot_game_running", "req-409");
    },
  });
  await openBotGames();

  click("Start a bot game");

  await screen.findByText("Playing. This takes a few seconds");
  expect(server.count("GET /bot-games")).toBe(2);
  expect(
    (
      screen.getByRole("button", {
        name: "Start a bot game",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  expect(
    screen.getAllByText(
      "A bot game is already waiting or being played. Wait for it to finish.",
    ),
  ).toHaveLength(1);
});

test("a goal that was removed (422) says to set one and reloads the goals", async () => {
  let goals = [aGoal()];
  const server = botGamesBackend([], {
    "GET /goals": () => reply(goals),
    "POST /bot-games": () => {
      goals = [];
      return failure(422, "goal_needed", "req-422");
    },
  });
  await openBotGames();

  click("Start a bot game");

  await screen.findByText(/Set a rating goal first/);
  expect(server.count("GET /goals")).toBe(2);
  expect(screen.queryByRole("button", { name: "Start a bot game" })).toBeNull();
});

test("a 503 shows the service message with its request ID, and the button works again", async () => {
  botGamesBackend([], {
    "POST /bot-games": () => failure(503, "service_unavailable", "req-503"),
  });
  await openBotGames();

  click("Start a bot game");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "The service is unavailable. Try again in a minute.",
  );
  expect(alert.textContent).toContain("Request ID: req-503");
  expect(
    (
      screen.getByRole("button", {
        name: "Start a bot game",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(false);
});

test("a list that cannot be read says so and loads on Try again", async () => {
  let up = false;
  const server = botGamesBackend([], {
    "GET /bot-games": () =>
      up ? reply([aBotGame()]) : failure(500, "internal_error", "req-list"),
  });
  await renderAt("/bot-games", session);
  await advance(7000);
  await screen.findByRole("alert");
  expect(screen.getByRole("alert").textContent).toContain(
    "Request ID: req-list",
  );

  up = true;
  click("Try again");

  await screen.findByRole("list");
  expect(rows()).toHaveLength(1);
  expect(server.count("GET /bot-games")).toBeGreaterThan(1);
});

test("a goals list that cannot be read still shows the games", async () => {
  botGamesBackend([aBotGame()], {
    "GET /goals": () => failure(500, "internal_error", "req-goals"),
  });
  await renderAt("/bot-games", session);
  await screen.findByRole("alert");
  await advance(5000);

  expect(
    within(screen.getByRole("alert")).getByText("Request ID: req-goals"),
  ).toBeDefined();
  expect(screen.getByRole("list")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Start a bot game" })).toBeNull();
});
