import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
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

const GRACE_MS = 150;

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms));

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
    fireEvent.keyDown(button, { key: "Escape" });
    expect(tip?.hidden).toBe(true);

    fireEvent.pointerEnter(button);
    fireEvent.pointerLeave(button);
    wait(GRACE_MS);
    expect(tip?.hidden).toBe(true);

    fireEvent.focus(button);
    fireEvent.blur(button);
    expect(tip?.hidden).toBe(true);
  },
);

test("lets the pointer cross the gap from the button onto the tooltip, which stays open while the pointer is on either", () => {
  render(show(0));
  const button = flaggedButton();
  const tip = tipOf(button) as HTMLElement;

  fireEvent.pointerEnter(button);
  fireEvent.pointerLeave(button);
  wait(GRACE_MS - 50);
  expect(tip.hidden).toBe(false);
  fireEvent.pointerEnter(tip);
  wait(GRACE_MS * 10);
  expect(tip.hidden).toBe(false);

  fireEvent.pointerLeave(tip);
  wait(GRACE_MS - 50);
  expect(tip.hidden).toBe(false);
  fireEvent.pointerEnter(button);
  wait(GRACE_MS * 10);
  expect(tip.hidden).toBe(false);

  fireEvent.pointerLeave(button);
  wait(GRACE_MS);
  expect(tip.hidden).toBe(true);
});

test("closes on Escape pressed anywhere in the page, even when the tooltip was opened by hover alone", () => {
  render(show(0));
  const button = flaggedButton();
  const tip = tipOf(button) as HTMLElement;
  expect(document.activeElement).toBe(document.body);

  fireEvent.pointerEnter(button);
  expect(tip.hidden).toBe(false);
  fireEvent.keyDown(document, { key: "a" });
  expect(tip.hidden).toBe(false);
  fireEvent.keyDown(document, { key: "Escape" });

  expect(tip.hidden).toBe(true);
});

test("takes no pointer events away from the tooltip, so a pointer can rest on it", () => {
  render(show(0));

  expect(tipOf(flaggedButton())?.className).not.toContain(
    "pointer-events-none",
  );
});

test("keeps the tooltip open while the button has focus, after the pointer has left and after a scroll, and moves it with the button", () => {
  render(show(0));
  const button = flaggedButton();
  const tip = tipOf(button) as HTMLElement;
  const at = (top: number) =>
    vi.spyOn(button, "getBoundingClientRect").mockReturnValue({
      left: 100,
      width: 50,
      top,
      bottom: top + 44,
    } as DOMRect);
  at(300);

  button.focus();
  fireEvent.focus(button);
  fireEvent.pointerEnter(button);
  fireEvent.pointerLeave(button);
  wait(GRACE_MS * 10);
  expect(tip.hidden).toBe(false);
  expect(tip.style.top).toBe("292px");

  at(200);
  fireEvent.scroll(window);

  expect(tip.hidden).toBe(false);
  expect(tip.style.top).toBe("192px");
});

test("stops following the scroll once it is shut", () => {
  render(show(0));
  const button = flaggedButton();
  const tip = tipOf(button) as HTMLElement;
  const place = vi.spyOn(button, "getBoundingClientRect");

  fireEvent.focus(button);
  fireEvent.keyDown(button, { key: "Escape" });
  place.mockClear();
  fireEvent.scroll(window);

  expect(tip.hidden).toBe(true);
  expect(place).not.toHaveBeenCalled();
});

test("leaves other keys alone while the tooltip is open", () => {
  render(show(0));
  const button = flaggedButton();
  const tip = tipOf(button);

  fireEvent.focus(button);
  fireEvent.keyDown(button, { key: "a" });

  expect(tip?.hidden).toBe(false);
});
