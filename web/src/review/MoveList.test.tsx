import { render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { reviewedGame } from "@/test/reviewedGame";
import { MoveList } from "./MoveList";
import { replay } from "./position";

const replayed = replay(reviewedGame.moves);

afterEach(() => {
  vi.restoreAllMocks();
});

function layout(currentTop: number, scrollTop: number) {
  vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockImplementation(
    function (this: HTMLElement) {
      return this.hasAttribute("aria-current") ? currentTop : 0;
    },
  );
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(36);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(224);
  const list = screen.getByRole("list");
  Object.defineProperty(list, "scrollTop", {
    value: scrollTop,
    writable: true,
  });
  return list;
}

function show(position: number) {
  return (
    <MoveList
      replayed={replayed}
      mistakes={reviewedGame.flagged}
      position={position}
      onSelect={() => undefined}
    />
  );
}

test("scrolls down to a current move below the visible part of the list", () => {
  const { rerender } = render(show(1));
  const list = layout(500, 0);

  rerender(show(30));

  expect((list as HTMLElement).scrollTop).toBe(500 + 36 - 224);
});

test("scrolls up to a current move above the visible part of the list", () => {
  const { rerender } = render(show(30));
  const list = layout(100, 600);

  rerender(show(5));

  expect((list as HTMLElement).scrollTop).toBe(100);
});

test("leaves the list where it is while the current move is in view", () => {
  const { rerender } = render(show(30));
  const list = layout(150, 100);

  rerender(show(31));

  expect((list as HTMLElement).scrollTop).toBe(100);
});

test("leaves the list alone at the starting position, where no move is current", () => {
  const { rerender } = render(show(30));
  const list = layout(150, 100);

  rerender(show(0));

  expect((list as HTMLElement).scrollTop).toBe(100);
});
