import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { APP_NAME } from "@/lib/appName";
import { clock, feedback, square, status } from "@/test/boardVisionSession";
import {
  allMastered,
  progressWith,
  showProgress,
  today,
} from "@/test/boardVisionProgress";
import { getQueryClient, renderAt, session } from "@/test/helpers";
import type { Progress } from "../mastery";
import { currentProgress } from "../saving";
import { MISS_MS, REPLY_MS } from "./usePlaySession";

const hud = () => screen.getByRole("region", { name: "This session" });
const count = () => within(hud()).getByText(/^\d+ of 20$/).textContent;
const prompt = () => screen.getByTestId("prompt").textContent;
const promptLine = () => screen.getByTestId("prompt-line").textContent;
const named = (name: string) => square(name).getAttribute("aria-label");
const progress = () => currentProgress(getQueryClient())!.steps.play;

function unlocked(play: Progress["steps"]["play"] = {}) {
  return progressWith({
    fw: allMastered("fw"),
    nw: allMastered("nw"),
    fb: allMastered("fb"),
    nb: allMastered("nb"),
    play,
  });
}

async function open(start: Progress = unlocked()) {
  await renderAt("/board-vision", session);
  showProgress(start);
  fireEvent.click(await screen.findByRole("link", { name: "Start session" }));
  await screen.findByRole("group", { name: /^Board seen from/ });
}

function move(from: string, to: string) {
  fireEvent.click(square(from));
  fireEvent.click(square(to));
}

const waitForPrompt = (san: string) =>
  waitFor(() => expect(prompt()).toBe(san), { timeout: REPLY_MS * 6 });

beforeEach(() => {
  vi.spyOn(Math, "random").mockReturnValue(0);
});

const matchMedia = window.matchMedia;

afterEach(() => {
  vi.restoreAllMocks();
  window.matchMedia = matchMedia;
  delete (Element.prototype as { animate?: unknown }).animate;
});

function reducedMotion() {
  window.matchMedia = (query) =>
    ({
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as unknown as MediaQueryList;
}

test("the session opens on its heading with the first move asked in big mono, and the squares are named by what stands on them", async () => {
  await open();

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Play the move",
  );
  expect(document.title).toBe(`Play the move, openings | ${APP_NAME}`);
  expect(
    screen.getByText("Openings, both sides. 20 moves, no clock."),
  ).toBeDefined();
  expect(within(hud()).getByText("Play")).toBeDefined();
  expect(count()).toBe("1 of 20");
  expect(prompt()).toBe("e4");
  expect(screen.getByTestId("prompt").className).toContain("font-mono");
  expect(promptLine()).toBe("Italian Game, move 1, as White");
  expect(status()).toBe("Italian Game, as White. Play e4.");
  expect(feedback()).toBe(
    "Answer at your pace. Quick answers, about 3 seconds, count toward mastery.",
  );
  expect(
    screen.getByRole("group", {
      name: "Board seen from White's side, no coordinates. Arrow keys move between squares, Enter picks.",
    }),
  ).toBeDefined();
  expect(named("e2")).toBe("White pawn");
  expect(named("g1")).toBe("White knight");
  expect(named("d8")).toBe("Black queen");
  expect(named("e4")).toBe("Empty square");
  expect(
    screen.getByText(
      "Click your piece, then its square. Arrow keys and Enter work too.",
    ),
  ).toBeDefined();
});

test("no square is ever named by a coordinate, only by what stands on it", async () => {
  await open();

  expect(
    new Set(
      Array.from(document.querySelectorAll("button[data-square]")).map(
        (button) => button.getAttribute("aria-label"),
      ),
    ),
  ).toEqual(
    new Set([
      "Empty square",
      "White pawn",
      "White rook",
      "White knight",
      "White bishop",
      "White queen",
      "White king",
      "Black pawn",
      "Black rook",
      "Black knight",
      "Black bishop",
      "Black queen",
      "Black king",
    ]),
  );
});

test("a picked piece is named as picked, and picking it again lets go", async () => {
  await open();

  fireEvent.click(square("e2"));
  expect(named("e2")).toBe("White pawn, picked");
  expect(square("e2").dataset.mark).toBe("selected");

  fireEvent.click(square("e2"));
  expect(named("e2")).toBe("White pawn");
});

test("a right move plays at once, says Right., and the opponent replies after a moment", async () => {
  clock();
  await open();

  move("e2", "e4");

  expect(named("e4")).toBe("White pawn");
  expect(named("e2")).toBe("Empty square");
  expect(feedback()).toBe("Right.");
  expect(count()).toBe("2 of 20");
  expect(named("e5")).toBe("Empty square");

  await waitForPrompt("Nf3");

  expect(named("e5")).toBe("Black pawn");
  expect(named("e7")).toBe("Empty square");
  expect(promptLine()).toBe("Italian Game, move 2, as White");
  expect(status()).toBe("Right. Black plays e5. Play Nf3.");
  expect(square("e4").dataset.mark).toBeUndefined();
  expect(square("e5").dataset.mark).toBe("right");
  expect(square("e7").dataset.mark).toBe("right");
});

test("each right move is an answer for its kind, timed from when it was asked", async () => {
  const time = clock();
  await open();

  move("e2", "e4");
  expect(progress().pawn).toMatchObject({ state: "learning", run: 1 });

  time.now = 10_000;
  await waitForPrompt("Nf3");
  time.now = 10_800;
  move("g1", "f3");

  expect(progress().piece).toMatchObject({ state: "learning", run: 1 });
});

test("a slow right move shows the time and does not count toward the run", async () => {
  const time = clock();
  await open();
  time.now = 4200;

  move("e2", "e4");

  expect(feedback()).toBe("Right, 4.2 s. Quick answers count toward mastery.");
  expect(progress().pawn).toMatchObject({ state: "learning", run: 0 });
  expect(count()).toBe("2 of 20");
});

test("a wrong move draws a dashed red arrow for the try and a blue one for the right move, then plays the right move", async () => {
  clock();
  await open();

  move("e2", "e3");

  expect(feedback()).toBe("Not that one. The blue arrow shows e4.");
  expect(status()).toBe("Not that one. The blue arrow shows e4.");
  expect(count()).toBe("1 of 20");
  expect(prompt()).toBe("e4");
  const arrows = Array.from(document.querySelectorAll("[data-tone]"));
  expect(arrows.map((arrow) => arrow.getAttribute("data-tone"))).toEqual([
    "try",
    "answer",
  ]);
  expect(
    document.querySelector('[data-tone="try"] [data-halo]'),
  ).not.toBeNull();
  expect(document.querySelector('[data-tone="answer"] [data-halo]')).toBeNull();
  expect(named("e2")).toBe("White pawn");
  expect(progress().pawn).toMatchObject({ state: "learning", run: 0 });

  await waitFor(
    () => expect(document.querySelector("[data-tone]")).toBeNull(),
    {
      timeout: MISS_MS * 3,
    },
  );
  expect(named("e4")).toBe("White pawn");
  expect(named("e2")).toBe("Empty square");
  expect(count()).toBe("2 of 20");
  await waitForPrompt("Nf3");
});

test("a try with the wrong piece is wrong too, and clicking on nothing first does nothing", async () => {
  clock();
  await open();

  fireEvent.click(square("e4"));
  expect(feedback()).toContain("Answer at your pace");

  move("g1", "f3");

  expect(feedback()).toBe("Not that one. The blue arrow shows e4.");
});

test("a miss puts a kind back to learning and starts its run again", async () => {
  clock();
  await open(
    unlocked({
      pawn: {
        state: "known",
        run: 3,
        runDays: 2,
        lastDay: today() - 1,
        due: today(),
      },
    }),
  );

  move("e2", "e3");

  expect(progress().pawn).toMatchObject({
    state: "learning",
    run: 0,
    runDays: 0,
    lastDay: null,
  });
});

test("the arrow keys move a cursor over the board and Enter picks, so a move can be made without a pointer", async () => {
  clock();
  await open();
  const start = square("e2");
  start.focus();

  fireEvent.click(document.activeElement!);
  expect(named("e2")).toBe("White pawn, picked");
  fireEvent.keyDown(document.activeElement!, { key: "ArrowUp" });
  fireEvent.keyDown(document.activeElement!, { key: "ArrowUp" });
  expect(document.activeElement).toBe(square("e4"));
  fireEvent.click(document.activeElement!);

  expect(named("e4")).toBe("White pawn");
  expect(feedback()).toBe("Right.");
});

test("a quick right move that completes a run moves a kind up, in the words of the mock", async () => {
  clock();
  await open(
    unlocked({
      pawn: {
        state: "learning",
        run: 2,
        runDays: 1,
        lastDay: today() - 1,
        due: today(),
      },
    }),
  );

  move("e2", "e4");

  expect(feedback()).toBe("Right. Pawn moves mastered.");
  expect(progress().pawn!.state).toBe("mastered");
  expect(within(hud()).getByText("Pawn moves").tagName).toBe("B");
});

test("a whole line is played move by move, and the next one starts from the other side", async () => {
  clock();
  await open();
  const line = [
    ["e2", "e4"],
    ["g1", "f3"],
    ["f1", "c4"],
    ["c2", "c3"],
    ["d2", "d4"],
    ["c3", "d4"],
  ] as const;

  for (const [at, [from, to]] of line.entries()) {
    move(from, to);
    expect(count()).toBe(`${at + 2} of 20`);
    if (at < line.length - 1)
      await waitForPrompt(["Nf3", "Bc4", "c3", "d4", "cxd4"][at]!);
  }

  expect(feedback()).toBe("Right.");
  await waitFor(
    () =>
      expect(promptLine()).toBe(
        "Italian Game, Two Knights Defence, as Black. White moves first.",
      ),
    { timeout: 4000 },
  );
  expect(
    screen.getByRole("group", { name: /^Board seen from Black's side/ }),
  ).toBeDefined();
  expect(prompt()).toBe("…");
  expect(named("e1")).toBe("White king");
  expect(Array.from(document.querySelectorAll("button[data-square]"))[0]).toBe(
    square("h1"),
  );

  await waitForPrompt("e5");

  expect(promptLine()).toBe(
    "Italian Game, Two Knights Defence, move 1, as Black",
  );
  expect(status()).toBe("White plays e4. Play e5.");
  expect(named("e4")).toBe("White pawn");

  move("e7", "e5");

  expect(feedback()).toBe("Right.");
  expect(count()).toBe("8 of 20");
}, 20_000);

test("ending early keeps what you answered and opens the end view for the openings", async () => {
  clock();
  await open();
  move("e2", "e4");

  fireEvent.click(screen.getByRole("button", { name: "End session" }));

  await screen.findByRole("heading", { level: 1, name: "Session ended." });
  expect(
    screen.getByText("Play the move, openings. 1 of 1 right."),
  ).toBeDefined();
  expect(screen.getByText("Tomorrow, 0 kinds due.")).toBeDefined();
});

test("a miss that ends the session early is listed by its move, in mono", async () => {
  clock();
  await open();
  move("e2", "e3");

  fireEvent.click(screen.getByRole("button", { name: "End session" }));

  await screen.findByRole("heading", { level: 1, name: "Session ended." });
  const review = screen.getByRole("region", { name: "Needs review" });
  expect(within(review).getByText("1 move")).toBeDefined();
  expect(within(review).getByText("e4").className).toContain("font-mono");
  expect(screen.getByText("Tomorrow, 1 kind due.")).toBeDefined();
});

test("a mastered step can be practised again, and a quick right move keeps the kind mastered", async () => {
  clock();
  const router = await renderAt("/board-vision", session);
  showProgress(
    progressWith({
      fw: allMastered("fw"),
      nw: allMastered("nw"),
      fb: allMastered("fb"),
      nb: allMastered("nb"),
      play: allMastered("play"),
    }),
  );
  await act(() =>
    router.navigate({
      to: "/board-vision/session/$step",
      params: { step: "play" },
    }),
  );
  await screen.findByRole("group", { name: /^Board seen from/ });

  expect(prompt()).toBe("e4");
  move("e2", "e4");
  expect(feedback()).toBe("Right.");
  expect(progress().pawn!.state).toBe("mastered");
});

test("pieces slide into place for a moment", async () => {
  clock();
  const animate = vi.fn();
  Element.prototype.animate = animate;
  await open();

  move("e2", "e4");

  expect(animate).toHaveBeenCalledTimes(1);
  expect(animate.mock.calls[0]![0]).toEqual([
    { transform: "translate(0%, 200%)" },
    { transform: "none" },
  ]);
  expect(animate.mock.calls[0]![1]).toMatchObject({ duration: 280 });
  await waitForPrompt("Nf3");
  expect(animate).toHaveBeenCalledTimes(2);
});

test("under reduced motion nothing slides, and the opponent still replies after the same moment", async () => {
  clock();
  const animate = vi.fn();
  Element.prototype.animate = animate;
  reducedMotion();
  await open();

  move("e2", "e4");
  await waitForPrompt("Nf3");

  expect(animate).not.toHaveBeenCalled();
  expect(named("e5")).toBe("Black pawn");
});
