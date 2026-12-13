import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { prefersReducedMotion } from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";
import { MoveList } from "./MoveList";
import { replay } from "./position";

const replayed = replay(reviewedGame.moves);
const BLUNDER = reviewedGame.flagged.find((m) => m.severity === "blunder")!;
const BLUNDER_SAN = replayed.sans[BLUNDER.half_move - 1];

function show(
  position: number,
  onSelect: (position: number) => void = () => undefined,
) {
  return (
    <MoveList
      replayed={replayed}
      mistakes={reviewedGame.flagged}
      position={position}
      onSelect={onSelect}
    />
  );
}

const flaggedButton = () =>
  screen.getByRole("button", { name: new RegExp(`^${BLUNDER_SAN}Blunder`) });

const tipOf = (button: HTMLElement) =>
  document.getElementById(button.getAttribute("aria-describedby") ?? "");

test("lists every move in a card, a move number to each pair, and picks the move pressed", () => {
  const picked: number[] = [];
  render(show(1, (position) => void picked.push(position)));

  const card = within(screen.getByRole("region", { name: "Moves" }));
  expect(card.getAllByRole("listitem")).toHaveLength(
    Math.ceil(replayed.sans.length / 2),
  );
  expect(card.getByText("1.")).toBeDefined();
  expect(card.getAllByRole("button")).toHaveLength(replayed.sans.length);

  fireEvent.click(card.getByRole("button", { name: "Nf3" }));

  expect(picked).toEqual([3]);
});

test("fills the current move with cobalt and says so", () => {
  render(show(3));

  const current = screen.getByRole("button", { name: "Nf3" });
  expect(current.getAttribute("aria-current")).toBe("true");
  expect(current.className).toContain("bg-cobalt");
  expect(
    screen.getByRole("button", { name: "e4" }).hasAttribute("aria-current"),
  ).toBe(false);
});

test("marks a flagged move with its mark and a hidden shape, and says the word to readers", () => {
  render(show(0));

  const button = flaggedButton();
  expect(button.textContent).toBe(`${BLUNDER_SAN}?? Blunder`);
  expect(button.querySelector("svg[data-shape='diamond']")).not.toBeNull();
  expect(
    button.querySelector("svg")?.closest("[aria-hidden='true']"),
  ).not.toBeNull();
});

test("gives a flagged move a tooltip that describes it, shut until it is wanted", () => {
  render(show(0));

  const tip = tipOf(flaggedButton());
  expect(tip?.getAttribute("role")).toBe("tooltip");
  expect(tip?.textContent).toBe("Blunder: 74% → 50%");
  expect(tip?.hidden).toBe(true);
  expect(
    screen.getByRole("button", { name: "e4" }).hasAttribute("aria-describedby"),
  ).toBe(false);
  expect(screen.getAllByRole("tooltip", { hidden: true })).toHaveLength(
    reviewedGame.flagged.length,
  );
});

test.each([true, false])(
  "shows the tooltip on focus and on hover, and Escape closes it, with reduced motion %s",
  (reduced) => {
    prefersReducedMotion(reduced);
    render(show(0));
    const button = flaggedButton();
    const tip = tipOf(button);

    fireEvent.focus(button);
    expect(tip?.hidden).toBe(false);
    fireEvent.keyDown(button, { key: "Escape" });
    expect(tip?.hidden).toBe(true);

    fireEvent.pointerEnter(button);
    expect(tip?.hidden).toBe(false);
    fireEvent.pointerLeave(button);
    expect(tip?.hidden).toBe(true);

    fireEvent.focus(button);
    fireEvent.blur(button);
    expect(tip?.hidden).toBe(true);
  },
);

test("keeps the tooltip open when the pointer leaves a button that still has focus, and closes it on scroll", () => {
  render(show(0));
  const button = flaggedButton();
  const tip = tipOf(button);

  button.focus();
  fireEvent.focus(button);
  fireEvent.pointerLeave(button);
  expect(tip?.hidden).toBe(false);

  fireEvent.scroll(window);
  expect(tip?.hidden).toBe(true);
});

test("leaves other keys alone while the tooltip is open", () => {
  render(show(0));
  const button = flaggedButton();
  const tip = tipOf(button);

  fireEvent.focus(button);
  fireEvent.keyDown(button, { key: "a" });

  expect(tip?.hidden).toBe(false);
});
