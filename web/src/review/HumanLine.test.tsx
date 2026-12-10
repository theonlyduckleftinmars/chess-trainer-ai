import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { HumanLine } from "./HumanLine";

const move = (san: string, pct: number) => ({ san, uci: "a2a3", pct });
const ALL = [move("Nf3", 41), move("Nc3", 22), move("e4", 12)];

test.each([
  [
    3,
    ALL,
    "Players near your goal (1500) most often play Nf3 (41%). Also Nc3 (22%), e4 (12%).",
  ],
  [
    2,
    ALL.slice(0, 2),
    "Players near your goal (1500) most often play Nf3 (41%). Also Nc3 (22%).",
  ],
  [
    1,
    ALL.slice(0, 1),
    "Players near your goal (1500) most often play Nf3 (41%).",
  ],
])("says what players near the goal play, with %i move", (_, moves, text) => {
  const { container } = render(<HumanLine moves={moves} rating={1500} />);

  expect(container.textContent).toBe(text);
});

test.each([
  [
    "leaves out an also move at 0%",
    [move("Nf3", 41), move("Nc3", 22), move("e4", 0)],
    "Players near your goal (1500) most often play Nf3 (41%). Also Nc3 (22%).",
  ],
  [
    "says no also when every other move is at 0%",
    [move("Nf3", 41), move("Nc3", 0), move("e4", 0)],
    "Players near your goal (1500) most often play Nf3 (41%).",
  ],
  [
    "keeps an also move at 1%",
    [move("Nf3", 41), move("Nc3", 1)],
    "Players near your goal (1500) most often play Nf3 (41%). Also Nc3 (1%).",
  ],
  [
    "keeps the most common move even at 0%",
    [move("Nf3", 0), move("Nc3", 0)],
    "Players near your goal (1500) most often play Nf3 (0%).",
  ],
])("%s", (_, moves, text) => {
  const { container } = render(<HumanLine moves={moves} rating={1500} />);

  expect(container.textContent).toBe(text);
});

test("names the most common move in bold", () => {
  const { container } = render(<HumanLine moves={ALL} rating={1500} />);

  expect(container.querySelectorAll("strong")).toHaveLength(1);
  expect(container.querySelector("strong")?.textContent).toBe("Nf3");
});

test.each([
  ["null", null, 1500],
  ["empty", [], 1500],
  ["given with no rating", ALL, null],
])("says nothing when the moves are %s", (_, moves, rating) => {
  const { container } = render(<HumanLine moves={moves} rating={rating} />);

  expect(container.textContent).toBe("");
});

test("shows a move name as plain text, never as markup", () => {
  const { container } = render(
    <HumanLine
      moves={[move("<img src=x onerror=alert(1)>", 90)]}
      rating={1500}
    />,
  );

  expect(container.querySelector("img")).toBeNull();
  expect(container.textContent).toContain("<img src=x onerror=alert(1)>");
});
