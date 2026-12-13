import { fireEvent, screen, within } from "@testing-library/react";
import { Chessboard } from "react-chessboard";
import { expect, test, vi } from "vitest";
import { renderAt } from "@/test/helpers";
import { DEMO_FEN } from "./demoMoves";

vi.mock("react-chessboard", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-chessboard")>();
  return { ...actual, Chessboard: vi.fn(actual.Chessboard) };
});

const BOARD_LOAD_MS = 5000;

const STORED = {
  1100: {
    answer:
      "Players near 1100 most often play Bg5 (31%). Also b4 (18%), h3 (11%).",
    arrow: ["c1", "g5"],
  },
  1500: {
    answer:
      "Players near 1500 most often play b4 (22%). Also Ne1 (19%), Bg5 (19%).",
    arrow: ["b2", "b4"],
  },
  1900: {
    answer:
      "Players near 1900 most often play Ne1 (50%). Also b4 (29%), Nd2 (5%).",
    arrow: ["f3", "e1"],
  },
} as const;

function answer() {
  const text = screen.getByText(/^Players near \d+ most often play/);
  return { text: text.textContent?.replace(/\s+/g, " "), element: text };
}

function lastBoardOptions() {
  const options = vi
    .mocked(Chessboard)
    .mock.calls.map(([props]) => props.options)
    .findLast((drawn) => drawn?.position === DEMO_FEN);
  if (!options) throw new Error("the board has not been drawn");
  return options;
}

test("the goal switch is one group of three native radios, with 1500 picked first", async () => {
  await renderAt("/");

  const radios = within(
    screen.getByRole("group", { name: "Pick a goal" }),
  ).getAllByRole<HTMLInputElement>("radio");

  expect(radios.map((radio) => radio.type)).toEqual(Array(3).fill("radio"));
  expect(radios.map((radio) => radio.labels?.[0].textContent)).toEqual([
    "1100",
    "1500",
    "1900",
  ]);
  expect(radios.map((radio) => radio.checked)).toEqual([false, true, false]);
  expect(new Set(radios.map((radio) => radio.name)).size).toBe(1);
});

test.each([1100, 1500, 1900] as const)(
  "shows the stored Maia-2 moves for %i and draws the likeliest one on the board",
  async (goal) => {
    await renderAt("/");
    await screen.findByRole(
      "img",
      { name: /^Chess board\./ },
      { timeout: BOARD_LOAD_MS },
    );

    fireEvent.click(screen.getByRole("radio", { name: String(goal) }));

    expect(answer().text).toBe(STORED[goal].answer);
    expect(lastBoardOptions()).toMatchObject({ position: DEMO_FEN });
    expect(
      lastBoardOptions().arrows?.map((arrow) => [
        arrow.startSquare,
        arrow.endSquare,
      ]),
    ).toEqual([STORED[goal].arrow]);
    const named = STORED[goal].answer.split(" ")[6];
    expect(
      screen
        .getByRole("img", { name: /^Chess board\./ })
        .getAttribute("aria-label"),
    ).toContain(`A black arrow shows ${named},`);
  },
);

test("the answer sits in a polite live region and fades only after a pick", async () => {
  await renderAt("/");

  expect(answer().element.parentElement?.getAttribute("aria-live")).toBe(
    "polite",
  );
  expect(answer().element.className).not.toContain("animate-fade");

  fireEvent.click(screen.getByRole("radio", { name: "1900" }));

  expect(answer().element.className).toContain("motion-safe:animate-fade");
});

test("names the position and its example status in words, outside the image", async () => {
  await renderAt("/");

  const image = await screen.findByRole(
    "img",
    { name: /^Chess board\./ },
    { timeout: BOARD_LOAD_MS },
  );
  const caption = screen.getByText(
    "Move 9, White to play. An example position.",
  );

  expect(image.getAttribute("aria-label")).toContain(caption.textContent);
  expect(caption.getAttribute("aria-hidden")).toBe("true");
  expect(image.contains(caption)).toBe(false);
  expect(screen.queryByText("Better move")).toBeNull();
});
