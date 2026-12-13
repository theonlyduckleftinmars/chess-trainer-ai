import { expect, test, type Page } from "@playwright/test";
import type { Severity } from "../src/lib/vocab";
import base from "../src/test/fixtures/reviewedGame.json" with { type: "json" };
import { readBoard } from "./boardPixels";
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { expectReadable } from "./readable";
import { answerAuth, seed, signInAs } from "./signedIn";

const MIN_CONTRAST = 3;
const MIN_COORDINATE_PX = 11;
const NORMAL_TEXT = 4.5;
const OWN_COLOUR_TOLERANCE = 12;
const TINT_TOLERANCE = 12;

type Scene = {
  name: string;
  userColor: "white" | "black";
  moves: string;
  better: string;
  played: string;
  human: string;
  endsOn: Record<"better" | "goal", string>;
  endsOnBlackPiece: boolean;
  goalCovered?: true;
  goalDropped?: true;
};

const scenes: Scene[] = [
  {
    name: "the user as Black",
    userColor: "black",
    moves: "e2e4 e7e5 g1f3",
    better: "f8c5",
    human: "b8c6",
    played: "d7d6",
    endsOn: { better: "c5", goal: "c6" },
    endsOnBlackPiece: false,
  },
  {
    name: "a better move that captures a black piece",
    userColor: "white",
    moves: "e2e4 e7e5 g1f3 b8c6 d2d4 e5d4 f3d4 c6d4 d1d4 d8f6",
    better: "d4f6",
    human: "b1c3",
    played: "c1e3",
    endsOn: { better: "f6", goal: "c3" },
    endsOnBlackPiece: true,
  },
  {
    name: "both arrows into one square",
    userColor: "white",
    moves: "e2e4 e7e5 g1f3 b8c6 d2d4 d7d6",
    better: "d4e5",
    human: "f3e5",
    played: "f1e2",
    endsOn: { better: "e5", goal: "e5" },
    endsOnBlackPiece: true,
  },
  {
    name: "a knight move",
    userColor: "white",
    moves: "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6",
    better: "f3e5",
    human: "d2d4",
    played: "d2d3",
    endsOn: { better: "e5", goal: "d4" },
    endsOnBlackPiece: true,
  },
  {
    name: "a one-square move",
    userColor: "white",
    moves: "e2e4 e7e5 g1f3 b8c6 f1b5 g8f6",
    better: "b5c6",
    human: "e1g1",
    played: "d2d3",
    endsOn: { better: "c6", goal: "g1" },
    endsOnBlackPiece: true,
  },
  {
    name: "a knight and a rook-file move into one square along the same axis",
    userColor: "white",
    moves: "e2e4 e7e5 g1f3 b8c6 d2d4 e5d4",
    better: "f3d4",
    human: "d1d4",
    played: "f1c4",
    endsOn: { better: "d4", goal: "d4" },
    endsOnBlackPiece: true,
    goalCovered: true,
  },
  {
    name: "the same two moves, with the queen as the better move",
    userColor: "white",
    moves: "e2e4 e7e5 g1f3 b8c6 d2d4 e5d4",
    better: "d1d4",
    human: "f3d4",
    played: "f1c4",
    endsOn: { better: "d4", goal: "d4" },
    endsOnBlackPiece: true,
    goalCovered: true,
  },
  {
    name: "a pawn push and a knight into one square along the same axis",
    userColor: "white",
    moves: "d2d3 e7e5 g1f3 b8c6",
    better: "d3d4",
    human: "f3d4",
    played: "e2e4",
    endsOn: { better: "d4", goal: "d4" },
    endsOnBlackPiece: false,
    goalCovered: true,
  },
  {
    name: "a knight as the better move and a pawn push along its last leg, which would hide the goal arrow whole",
    userColor: "white",
    moves: "d2d3 e7e5 g1f3 b8c6",
    better: "f3d4",
    human: "d3d4",
    played: "e2e4",
    endsOn: { better: "d4", goal: "d4" },
    endsOnBlackPiece: false,
    goalDropped: true,
  },
];

const contrastScene: Scene = {
  name: "long arrows over empty squares of both colours",
  userColor: "white",
  moves: "a2a4 a7a5 a1a3 a8a6 h2h4 h7h5 h1h3 h8h6",
  better: "a3d3",
  human: "h3e3",
  played: "g1f3",
  endsOn: { better: "d3", goal: "e3" },
  endsOnBlackPiece: false,
};

function uci(moves: string) {
  return moves.split(" ");
}

function gameFor(scene: Scene, severity?: Severity) {
  const moves = uci(scene.moves);
  const mistake = {
    ...base.flagged[0],
    ...(severity ? { severity } : {}),
    half_move: moves.length + 1,
    move: scene.played,
    best_move: scene.better,
    human_moves: [{ san: "x", uci: scene.human, pct: 40 }],
  };
  return {
    ...base,
    user_color: scene.userColor,
    moves: [...moves, scene.played],
    win_chances: Array.from({ length: moves.length + 2 }, () => 50),
    human_rating: 1700,
    flagged: [mistake],
  };
}

async function openBoard(page: Page, scene: Scene, severity?: Severity) {
  const game = gameFor(scene, severity);
  await answerApi(page, { [`GET /games/${game.id}`]: { data: game } });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(`/games/${game.id}`);
  const plate = page.getByRole("img", { name: /^Chess board\./ });
  await expect(plate.locator("marker")).toHaveCount(scene.goalDropped ? 1 : 2);
  return plate;
}

for (const scene of scenes) {
  test(`the arrowheads stay readable on the real board: ${scene.name}`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    const plate = await openBoard(page, scene);

    const reading = await readBoard(plate);

    expect(reading.arrows.map((arrow) => arrow.kind).sort()).toEqual(
      scene.goalDropped ? ["better"] : ["better", "goal"],
    );
    if (scene.goalDropped) {
      await expect(plate).not.toHaveAttribute("aria-label", /black arrow/);
    }
    for (const arrow of reading.arrows) {
      expect(arrow.endSquare).toBe(scene.endsOn[arrow.kind]);
      if (scene.goalCovered && arrow.kind === "goal") continue;
      expect(
        Math.min(...arrow.head),
        `${arrow.kind} head`,
      ).toBeGreaterThanOrEqual(MIN_CONTRAST);
      expect(arrow.ownColour, `${arrow.kind} head hidden`).toBeLessThanOrEqual(
        OWN_COLOUR_TOLERANCE,
      );
      expect(
        Math.min(...arrow.tail),
        `${arrow.kind} tail`,
      ).toBeGreaterThanOrEqual(MIN_CONTRAST);
    }
    if (scene.endsOnBlackPiece) {
      expect(reading.arrows.map((arrow) => arrow.endPiece?.[0])).toContain("b");
    }
    await expectNoViolations(page, violations);
  });
}

test("both arrows reach 3:1 on light and dark squares, and the played move is tinted on both of its squares, measured on the real board", async ({
  page,
}) => {
  const plate = await openBoard(page, contrastScene);

  const reading = await readBoard(plate);

  const shades = (rows: { shade: string }[]) => [
    ...new Set(rows.map((row) => row.shade)),
  ];
  for (const kind of ["better", "goal"] as const) {
    const rows = reading.shaft.filter((sample) => sample.kind === kind);
    expect(shades(rows).sort(), `${kind} arrow squares`).toEqual([
      "dark",
      "light",
    ]);
    for (const row of rows) {
      expect(
        row.ratio,
        `${kind} arrow on ${row.shade} ${row.square}`,
      ).toBeGreaterThanOrEqual(MIN_CONTRAST);
    }
  }
  expect(shades(reading.tint).sort(), "tinted squares").toEqual([
    "dark",
    "light",
  ]);
  for (const row of reading.tint) {
    expect(
      row.pixel.every(
        (channel, i) => Math.abs(channel - row.expected[i]) <= TINT_TOLERANCE,
      ),
      `${row.shade} ${row.square} is the last-move tint over its wood`,
    ).toBe(true);
    expect(
      row.pixel.some(
        (channel, i) => Math.abs(channel - reading.bare[row.shade][i]) > 20,
      ),
      `${row.shade} ${row.square} differs from a bare square`,
    ).toBe(true);
  }
});

const stamps = [
  {
    severity: "blunder",
    mark: "??",
    disc: [229, 72, 77],
    ink: [255, 255, 255],
  },
  { severity: "mistake", mark: "?", disc: [227, 93, 11], ink: [255, 255, 255] },
  {
    severity: "inaccuracy",
    mark: "?!",
    disc: [255, 201, 60],
    ink: [29, 22, 0],
  },
] as const;

for (const stamp of stamps) {
  test(`the ${stamp.severity} stamp keeps its light colours in both schemes and its mark reaches 3:1 on its disc`, async ({
    page,
  }) => {
    const plate = await openBoard(page, contrastScene, stamp.severity);

    const drawn = plate.locator(`[data-stamp="${stamp.severity}"]`);
    await expect(drawn).toBeVisible();
    const reading = await drawn.evaluate((svg) => {
      const rgb = (css: string) =>
        css.match(/\d+/g)?.slice(0, 3).map(Number) ?? [];
      const linear = (channel: number) => {
        const value = channel / 255;
        return value <= 0.04045
          ? value / 12.92
          : ((value + 0.055) / 1.055) ** 2.4;
      };
      const luminance = (colour: number[]) =>
        0.2126 * linear(colour[0]) +
        0.7152 * linear(colour[1]) +
        0.0722 * linear(colour[2]);
      const text = svg.querySelector("text");
      const circle = svg.querySelector("circle");
      if (!text || !circle) throw new Error("the stamp is not drawn");
      const disc = rgb(getComputedStyle(circle).fill);
      const ink = rgb(getComputedStyle(text).fill);
      const [high, low] = [luminance(disc), luminance(ink)].sort(
        (a, b) => b - a,
      );
      return {
        mark: text.textContent,
        disc,
        ink,
        ratio: (high + 0.05) / (low + 0.05),
      };
    });

    expect(reading.mark).toBe(stamp.mark);
    expect(reading.disc).toEqual(stamp.disc);
    expect(reading.ink).toEqual(stamp.ink);
    expect(reading.ratio).toBeGreaterThanOrEqual(MIN_CONTRAST);
  });
}

test("coordinates are at least 11 px, and the caption and key read at AA", async ({
  page,
}) => {
  await openBoard(page, contrastScene);

  const sizes = await page.evaluate(() =>
    [...document.querySelectorAll("[data-square] > span span")].map((letter) =>
      parseFloat(getComputedStyle(letter).fontSize),
    ),
  );

  expect(sizes).toHaveLength(16);
  expect(Math.min(...sizes)).toBeGreaterThanOrEqual(MIN_COORDINATE_PX);
  await expectReadable(
    page.getByRole("img", { name: /^Chess board\./ }).locator("xpath=../.."),
  );
});

test("every coordinate reads at 4.5:1 on its own square, on both colours of square", async ({
  page,
}) => {
  await openBoard(page, contrastScene);

  const readings = await page.evaluate(() => {
    const rgb = (css: string) =>
      (css.match(/[\d.]+/g) ?? []).slice(0, 3).map(Number);
    const luminance = (colour: number[]) => {
      const [r, g, b] = colour.map((channel) => {
        const value = channel / 255;
        return value <= 0.04045
          ? value / 12.92
          : ((value + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    return [...document.querySelectorAll("[data-square] > span span")].map(
      (letter) => {
        const square = letter.closest("[data-square]");
        if (!square) throw new Error("a coordinate outside a square");
        const ground = rgb(getComputedStyle(square).backgroundColor);
        const [high, low] = [
          luminance(rgb(getComputedStyle(letter).color)),
          luminance(ground),
        ].sort((a, b) => b - a);
        return {
          square: square.getAttribute("data-square"),
          ground: ground.join(),
          ratio: (high + 0.05) / (low + 0.05),
        };
      },
    );
  });

  expect(readings).toHaveLength(16);
  expect(new Set(readings.map((reading) => reading.ground)).size).toBe(2);
  for (const reading of readings) {
    expect(
      reading.ratio,
      `coordinate on ${reading.square}`,
    ).toBeGreaterThanOrEqual(NORMAL_TEXT);
  }
});
