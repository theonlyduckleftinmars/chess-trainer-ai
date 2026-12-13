import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { reply } from "@/test/fakeServer";
import {
  aBatch,
  aPuzzle,
  BEST,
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
const bar = () =>
  screen.getByRole("progressbar", { name: "Puzzles in this set" });
const segments = () =>
  [...bar().children].map((segment) => segment.getAttribute("data-segment"));
const answerHeading = () =>
  screen.findByRole("heading", { level: 3, name: "The answer" });

test("a wrong try is a panel that names the try and its number, then says Not quite and what it costs", async () => {
  puzzlesBackend({ [POST]: () => reply(wrongGuess) });
  await openPuzzles();

  play(GAME_MOVE);
  const lead = await screen.findByText("Not quite.");

  const panel = lead.closest("[role='status'] > div") as HTMLElement;
  expect(within(panel).getByText(/^Try 1:/).textContent).toBe("Try 1: Nxe5");
  expect(lead.tagName).toBe("STRONG");
  expect(panel.textContent).toBe(
    "Try 1: Nxe5Not quite. Your winning chance goes from 62% to 40%. Your opponent's best reply would be Qxe5+.",
  );

  play(BEST);
  await waitFor(() => expect(screen.getByText(/^Try 2:/)).toBeDefined());
  expect(screen.getByText(/^Try 2:/).textContent).toBe("Try 2: d3");
});

test("the game's own move is a wrong try that leads with what it is", async () => {
  puzzlesBackend({
    [POST]: () => reply({ ...wrongGuess, result: "game_move" }),
  });
  await openPuzzles();

  play(GAME_MOVE);

  const lead = await screen.findByText(
    "That's the move you played in the game.",
  );
  expect(lead.tagName).toBe("STRONG");
});

test("a move that could not be checked is no try: it gets no number and no panel", async () => {
  puzzlesBackend({ [POST]: () => reply(notChecked("busy")) });
  await openPuzzles();

  play(BEST);

  await screen.findByText(/wasn't counted as wrong/);
  expect(screen.queryByText(/^Try \d+:/)).toBeNull();
});

test("a solved puzzle fills its segment and counts in today's solved, and the next one is the current segment", async () => {
  puzzlesBackend();
  await openPuzzles();
  expect(segments()).toEqual(["current", "open"]);
  expect(bar().getAttribute("aria-valuenow")).toBe("0");

  play(BEST);
  await answerHeading();

  expect(segments()).toEqual(["solved", "open"]);
  expect(bar().getAttribute("aria-valuenow")).toBe("1");
  expect(bar().getAttribute("aria-valuetext")).toBe("Puzzle 1 of 2, 1 solved");
  expect(screen.getByText(/solved in this set$/).textContent).toBe(
    "1 solved in this set",
  );

  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));
  await screen.findByRole("heading", { level: 2, name: "Puzzle 2 of 2" });
  expect(segments()).toEqual(["solved", "current"]);
});

test("a shown answer is not a solve, so its segment stays empty", async () => {
  puzzlesBackend({ [POST]: () => reply(revealed) });
  await openPuzzles();

  fireEvent.click(screen.getByRole("button", { name: "Show the answer" }));
  await answerHeading();
  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));
  await screen.findByRole("heading", { level: 2, name: "Puzzle 2 of 2" });

  expect(segments()).toEqual(["open", "current"]);
  expect(bar().getAttribute("aria-valuenow")).toBe("0");
});

test("the facts of a puzzle are its severity, its phase and whether it is new", async () => {
  puzzlesBackend({
    "GET /puzzles": () =>
      reply(
        aBatch([aPuzzle({ phase: "endgame", severity: "mistake" })], {
          due: 0,
          new: 1,
        }),
      ),
  });
  await openPuzzles();

  const facts = within(screen.getByRole("list", { name: "About this puzzle" }));
  expect(facts.getByText("Mistake in your game")).toBeDefined();
  expect(facts.getByText("Endgame")).toBeDefined();
  expect(facts.getByText("New puzzle")).toBeDefined();
});
