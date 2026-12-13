import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { failure, reply } from "@/test/fakeServer";
import {
  aBatch,
  aBlackPuzzle,
  aChecked,
  aPuzzle,
  askedFor,
  attemptsOf,
  BEST,
  gameIds,
  GAME_MOVE,
  notChecked,
  openPuzzles,
  puzzlesBackend,
  revealed,
  wrongGuess,
} from "@/test/puzzlesServer";

const POST = "POST /puzzles/attempts";
const select = () =>
  screen.getByRole("combobox", { name: "Your move" }) as HTMLSelectElement;
const play = (move: string) => {
  fireEvent.change(select(), { target: { value: move } });
  fireEvent.click(screen.getByRole("button", { name: "Play" }));
};
const answerHeading = () =>
  screen.findByRole("heading", { level: 3, name: "The answer" });
const statusText = () =>
  Array.from(document.querySelectorAll("[role='status']"))
    .map((node) => node.textContent)
    .join(" ");

test("a right move sends the counts, ends the try and puts focus on the answer", async () => {
  const server = puzzlesBackend();
  await openPuzzles();

  play(BEST);

  const heading = await answerHeading();
  await waitFor(() => expect(document.activeElement).toBe(heading));
  expect(attemptsOf(server)).toEqual([
    { game_id: gameIds[0], half_move: 7, move: BEST, wrong_tries: 0, hints: 0 },
  ]);
  expect(statusText()).toContain("Solved. Your winning chance stays at 62%.");
  expect(screen.queryByRole("combobox", { name: "Your move" })).toBeNull();
});

test("the answer names the better move and the game's move in words, explains, and shows the Maia line", async () => {
  puzzlesBackend();
  await openPuzzles();

  play(BEST);
  const panel = (await answerHeading()).closest("section") as HTMLElement;

  expect(
    within(panel).getByText(/^The better move:/).parentElement?.textContent,
  ).toBe("The better move: Pawn d2 to d3 (d3).");
  expect(
    within(panel).getByText(/^In the game you played:/).parentElement
      ?.textContent,
  ).toBe(
    "In the game you played: Knight f3 takes e5 (Nxe5). Your winning chance goes from 62% to 31%.",
  );
  expect(
    within(panel).getByText(
      "Nxe5 left the knight where the queen could take it.",
    ),
  ).toBeDefined();
  expect(panel.textContent).toContain(
    "Players near your goal (1000) most often play Nxe5 (41%). Also d3 (22%).",
  );
  expect(
    within(panel)
      .getByRole("link", { name: "Open this game" })
      .getAttribute("href"),
  ).toBe(`/games/${gameIds[0]}`);
  expect(
    within(panel).getByRole("button", { name: "Next puzzle" }),
  ).toBeDefined();
  const label = screen
    .getByRole("img", { name: /^Chess board\./ })
    .getAttribute("aria-label");
  expect(label).toContain(
    "The better move was d3. In the game you played Nxe5.",
  );
});

test("a wrong move counts one wrong try, gives both chances and the reply, and keeps focus on the select", async () => {
  const server = puzzlesBackend({ [POST]: () => reply(wrongGuess) });
  await openPuzzles();

  play(GAME_MOVE);

  await waitFor(() =>
    expect(statusText()).toContain(
      "Not quite. Your winning chance goes from 62% to 40%. Your opponent's best reply would be Qxe5+.",
    ),
  );
  expect(document.activeElement).toBe(select());
  expect(screen.queryByRole("heading", { name: "The answer" })).toBeNull();

  play(BEST);
  await waitFor(() => expect(attemptsOf(server)).toHaveLength(2));
  expect(attemptsOf(server)[1]).toMatchObject({ move: BEST, wrong_tries: 1 });
});

test.each(["busy", "engine_failed"])(
  "a move that could not be checked (%s) is said so, not counted wrong, and the try goes on",
  async (reason) => {
    let asked = 0;
    const server = puzzlesBackend({
      [POST]: () => reply(asked++ === 0 ? notChecked(reason) : wrongGuess),
    });
    await openPuzzles();

    play(BEST);
    await waitFor(() =>
      expect(statusText()).toContain("It wasn't counted as wrong."),
    );
    expect(screen.queryByRole("heading", { name: "The answer" })).toBeNull();
    expect(document.activeElement).toBe(select());

    play(BEST);
    await waitFor(() => expect(attemptsOf(server)).toHaveLength(2));
    expect(attemptsOf(server)[1]).toMatchObject({ wrong_tries: 0 });
    await waitFor(() => expect(statusText()).toContain("Not quite."));
    play(BEST);
    await waitFor(() => expect(attemptsOf(server)).toHaveLength(3));
    expect(attemptsOf(server)[2]).toMatchObject({ wrong_tries: 1 });
  },
);

test("the daily check limit is said in words, counts nothing, and leaves the answer to be shown", async () => {
  const server = puzzlesBackend({
    [POST]: (call) =>
      (call.body as { move: string | null }).move === null
        ? reply(revealed)
        : failure(429, "daily_puzzle_check_limit"),
  });
  await openPuzzles();

  play(BEST);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "You've reached today's limit of 100 move checks.",
  );
  expect(alert.textContent).toContain("You can still show the answer.");
  expect(screen.queryByRole("heading", { name: "The answer" })).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Show the answer" }));
  await answerHeading();
  expect(attemptsOf(server)[1]).toEqual({
    game_id: gameIds[0],
    half_move: 7,
    move: null,
    wrong_tries: 0,
    hints: 0,
  });
});

test.each([
  ["the write limit", () => failure(429, "rate_limited"), "Too many requests."],
  [
    "a 503",
    () => failure(503, "service_unavailable"),
    "The service is unavailable.",
  ],
])(
  "%s on an attempt shows its message and leaves the try open",
  async (_, handler, text) => {
    puzzlesBackend({ [POST]: handler });
    await openPuzzles();

    play(BEST);

    expect((await screen.findByRole("alert")).textContent).toContain(text);
    expect(screen.queryByRole("heading", { name: "The answer" })).toBeNull();
    expect(
      screen.getByRole("button", { name: "Show the answer" }),
    ).toBeDefined();
  },
);

test("a network error on an attempt asks for a retry in words and leaves the try open", async () => {
  puzzlesBackend({
    [POST]: () => {
      throw new TypeError("no network");
    },
  });
  await openPuzzles();

  play(BEST);

  expect((await screen.findByRole("alert")).textContent).toContain(
    "We couldn't reach the server.",
  );
  expect(select()).toBeDefined();
});

test("the two hints come in order, in words, and the count goes with the next move", async () => {
  const server = puzzlesBackend({ [POST]: () => reply(wrongGuess) });
  await openPuzzles();
  const hint = () =>
    screen.getByRole("button", { name: /^Hint:|^No more hints/ });

  expect(hint().textContent).toBe("Hint: what went wrong");
  fireEvent.click(hint());
  expect(statusText()).toContain(
    "Hint 1: In the game you left a piece to be taken.",
  );
  expect(statusText()).not.toContain("Hint 2");
  expect(hint().textContent).toBe("Hint: which piece");
  fireEvent.click(hint());
  expect(statusText()).toContain("Hint 2: Move your pawn on d2.");
  expect(hint().textContent).toBe("No more hints");
  expect((hint() as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(hint());
  expect(statusText().match(/Hint 2/g)).toHaveLength(1);

  play(GAME_MOVE);
  await waitFor(() => expect(attemptsOf(server)).toHaveLength(1));
  expect(attemptsOf(server)[0]).toMatchObject({ hints: 2 });
});

test("the status region adds its lines, so a screen reader hears only the new one", async () => {
  puzzlesBackend();
  await openPuzzles();
  fireEvent.click(screen.getByRole("button", { name: /^Hint:/ }));

  const region = screen.getByText(/^Hint 1:/).closest("[role='status']");
  expect(region?.getAttribute("aria-atomic")).toBe("false");
});

test("Show the answer sends no move, with the counts so far, and ends the try on the answer", async () => {
  let asked = 0;
  const server = puzzlesBackend({
    [POST]: () => reply(asked++ === 0 ? wrongGuess : revealed),
  });
  await openPuzzles();
  fireEvent.click(screen.getByRole("button", { name: /^Hint:/ }));
  play(GAME_MOVE);
  await waitFor(() => expect(statusText()).toContain("Not quite."));

  fireEvent.click(screen.getByRole("button", { name: "Show the answer" }));

  const heading = await answerHeading();
  await waitFor(() => expect(document.activeElement).toBe(heading));
  expect(attemptsOf(server)[1]).toEqual({
    game_id: gameIds[0],
    half_move: 7,
    move: null,
    wrong_tries: 1,
    hints: 1,
  });
  expect(statusText()).toContain("Here is the answer.");
});

test.each([
  [false, "smooth"],
  [true, "instant"],
])(
  "a result is scrolled into view once, with reduced motion %s moving %s, and a hint is not",
  async (reduced, behavior) => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: reduced,
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    puzzlesBackend({ [POST]: () => reply(wrongGuess) });
    await openPuzzles();
    fireEvent.click(screen.getByRole("button", { name: /^Hint:/ }));
    expect(scroll).not.toHaveBeenCalled();

    play(GAME_MOVE);

    await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1));
    expect(scroll).toHaveBeenCalledWith({ block: "nearest", behavior });
    expect((scroll.mock.contexts[0] as HTMLElement).textContent).toContain(
      "Not quite.",
    );
    fireEvent.click(screen.getByRole("button", { name: /^Hint:/ }));
    expect(scroll).toHaveBeenCalledTimes(1);
  },
);

const failedChecks = [
  {
    name: "the daily limit",
    handler: () => failure(429, "daily_puzzle_check_limit"),
    text: "You've reached today's limit of 100 move checks.",
  },
  {
    name: "the write limit",
    handler: () => failure(429, "rate_limited"),
    text: "Too many requests.",
  },
  {
    name: "a network error",
    handler: (): Response => {
      throw new TypeError("no network");
    },
    text: "We couldn't reach the server.",
  },
];
const motions = [
  { reduced: false, behavior: "smooth" },
  { reduced: true, behavior: "instant" },
] as const;

test.each(
  failedChecks.flatMap((check) =>
    motions.map((motion) => ({ ...check, ...motion })),
  ),
)(
  "the notice of $name is scrolled into view, with reduced motion $reduced moving $behavior",
  async ({ handler, text, reduced, behavior }) => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: reduced,
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    puzzlesBackend({ [POST]: handler });
    await openPuzzles();

    play(BEST);

    await screen.findByRole("alert");
    await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1));
    expect(scroll).toHaveBeenCalledWith({ block: "nearest", behavior });
    expect((scroll.mock.contexts[0] as HTMLElement).textContent).toContain(
      text,
    );
  },
);

test("while a check runs the board and Play take no second move", async () => {
  let release!: () => void;
  const server = puzzlesBackend({
    [POST]: () =>
      new Promise((resolve) => {
        release = () => resolve(reply(aChecked()));
      }),
  });
  await openPuzzles();

  play(BEST);
  await waitFor(() => expect(attemptsOf(server)).toHaveLength(1));
  const button = screen.getByRole("button", {
    name: "Play",
  }) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  expect(button.getAttribute("aria-busy")).toBe("true");
  expect(
    (
      screen.getByRole("button", {
        name: "Show the answer",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  fireEvent.click(document.querySelector("[data-tap='e4']")!);
  fireEvent.click(document.querySelector("[data-tap='e5']")!);
  fireEvent.change(select(), { target: { value: GAME_MOVE } });
  fireEvent.submit(button.closest("form")!);
  await new Promise((done) => setTimeout(done, 30));
  expect(attemptsOf(server)).toHaveLength(1);

  release();
  await answerHeading();
  expect(attemptsOf(server)).toHaveLength(1);
});

const at = (square: string) =>
  document
    .querySelector(`[data-square="${square}"] [data-piece]`)
    ?.getAttribute("data-piece") ?? null;

test("with the list off, a tapped move stays on its target and a line says it is being checked, until the result comes", async () => {
  let release!: () => void;
  const server = puzzlesBackend({
    [POST]: () =>
      new Promise((resolve) => {
        release = () => resolve(reply(wrongGuess));
      }),
  });
  await openPuzzles("/puzzles", false);
  expect(screen.queryByRole("combobox", { name: "Your move" })).toBeNull();
  expect(at("d2")).toBe("wP");

  fireEvent.click(document.querySelector("[data-tap='d2']")!);
  fireEvent.click(document.querySelector("[data-tap='d3']")!);

  await waitFor(() => expect(attemptsOf(server)).toHaveLength(1));
  expect(statusText()).toContain("Checking your move...");
  expect([at("d2"), at("d3")]).toEqual([null, "wP"]);

  release();
  await waitFor(() => expect(statusText()).toContain("Not quite."));
  expect(statusText()).not.toContain("Checking your move...");
  expect([at("d2"), at("d3")]).toEqual(["wP", null]);
});

test("showing the answer is not said to be a move being checked", async () => {
  let release!: () => void;
  const server = puzzlesBackend({
    [POST]: () =>
      new Promise((resolve) => {
        release = () => resolve(reply(revealed));
      }),
  });
  await openPuzzles("/puzzles", false);

  fireEvent.click(screen.getByRole("button", { name: "Show the answer" }));

  await waitFor(() => expect(attemptsOf(server)).toHaveLength(1));
  expect(statusText()).not.toContain("Checking your move...");
  expect(at("d2")).toBe("wP");
  release();
  await answerHeading();
});

test("Next puzzle opens the next one, turned to its side, and puts focus on its heading", async () => {
  puzzlesBackend();
  await openPuzzles();
  play(BEST);
  await answerHeading();

  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));

  const heading = await screen.findByRole("heading", {
    level: 2,
    name: "Puzzle 2 of 2",
  });
  await waitFor(() => expect(document.activeElement).toBe(heading));
  expect(
    screen
      .getByRole("img", { name: /^Chess board\./ })
      .getAttribute("aria-label"),
  ).toBe("Chess board. Black to move after e4.");
  expect(screen.getByText("Mistake in your game")).toBeDefined();
  expect(
    screen.getByText("1 to repeat, 1 new. From your 37 newest reviewed games."),
  ).toBeDefined();
});

test("the last Next puzzle reads a new batch, keeps focus on a heading while it loads, and ends on the done state", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  let batches = 0;
  const server = puzzlesBackend({
    "GET /puzzles": async () => {
      if (batches++ === 0) return reply(aBatch([aPuzzle()]));
      await held;
      return reply(
        aBatch([], { due: 0, new: 0, next_due_at: "2026-12-12T12:00:00Z" }),
      );
    },
  });
  await openPuzzles();
  play(BEST);
  await answerHeading();

  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));

  const loading = await screen.findByRole("heading", {
    level: 2,
    name: "Loading your next puzzles...",
  });
  expect(document.activeElement).toBe(loading);
  release();
  const done = await screen.findByRole("heading", {
    level: 2,
    name: "You're done for now",
  });
  await waitFor(() => expect(document.activeElement).toBe(done));
  expect(askedFor(server)).toHaveLength(2);
  expect(document.activeElement).not.toBe(document.body);
});

test("a new batch that fails to load puts focus on the failure heading", async () => {
  let batches = 0;
  puzzlesBackend({
    "GET /puzzles": () =>
      batches++ === 0
        ? reply(aBatch([aPuzzle()]))
        : failure(503, "service_unavailable"),
  });
  await openPuzzles();
  play(BEST);
  await answerHeading();

  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));

  const failed = await screen.findByRole("heading", {
    level: 2,
    name: "We couldn't load your puzzles",
  });
  await waitFor(() => expect(document.activeElement).toBe(failed));
});

test("a repeat that is done is taken off the to repeat count, and a new one off the new count", async () => {
  puzzlesBackend({
    "GET /puzzles": () =>
      reply(
        aBatch([aPuzzle({ repeat: true }), aBlackPuzzle()], {
          due: 3,
          new: 5,
        }),
      ),
  });
  await openPuzzles();
  expect(
    screen.getByText("3 to repeat, 5 new. From your 37 newest reviewed games."),
  ).toBeDefined();
  play(BEST);
  await answerHeading();

  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));

  expect(
    await screen.findByText(
      "2 to repeat, 5 new. From your 37 newest reviewed games.",
    ),
  ).toBeDefined();
});

test.each([
  ["a 404", () => failure(404, "not_found")],
  ["a 422 that the move is not flagged", () => failure(422, "not_flagged")],
  ["a 422 that the move is not legal", () => failure(422, "illegal_move")],
  ["a 422 on the request", () => failure(422, "invalid_request")],
])(
  "%s drops the puzzle, reads the batch again and says so",
  async (_, handler) => {
    let batches = 0;
    const server = puzzlesBackend({
      "GET /puzzles": () =>
        reply(
          batches++ === 0
            ? aBatch([aPuzzle()])
            : aBatch([aBlackPuzzle()], { due: 0, new: 1 }),
        ),
      [POST]: handler,
    });
    await openPuzzles();

    play(BEST);

    const heading = await screen.findByRole("heading", {
      level: 2,
      name: "Puzzle 1 of 1",
    });
    await waitFor(() => expect(askedFor(server)).toHaveLength(2));
    await waitFor(() =>
      expect(
        screen
          .getByRole("img", { name: /^Chess board\./ })
          .getAttribute("aria-label"),
      ).toBe("Chess board. Black to move after e4."),
    );
    expect(
      screen.getByText(
        "That puzzle isn't available any more, so here are fresh ones.",
      ),
    ).toBeDefined();
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole("heading", { level: 2, name: "Puzzle 1 of 1" }),
      ),
    );
    expect(heading).toBeDefined();
  },
);

test("the notice about a dropped puzzle goes away on the next puzzle", async () => {
  let batches = 0;
  puzzlesBackend({
    "GET /puzzles": () =>
      reply(batches++ === 0 ? aBatch([aPuzzle()]) : aBatch([aBlackPuzzle()])),
    [POST]: (call) =>
      (call.body as { half_move: number }).half_move === 7
        ? failure(404, "not_found")
        : reply(aChecked()),
  });
  await openPuzzles();
  play(BEST);
  await screen.findByText(/isn't available any more/);
  await screen.findByRole("combobox", { name: "Your move" });
  play("e7e5");
  await answerHeading();

  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));

  await waitFor(() =>
    expect(screen.queryByText(/isn't available any more/)).toBeNull(),
  );
});

test("a move by tapping the board is sent like one chosen from the list", async () => {
  const server = puzzlesBackend();
  await openPuzzles();

  fireEvent.click(document.querySelector("[data-tap='d2']")!);
  fireEvent.click(document.querySelector("[data-tap='d3']")!);

  await answerHeading();
  expect(attemptsOf(server)[0]).toMatchObject({ move: BEST });
});
