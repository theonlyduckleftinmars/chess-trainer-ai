import { act, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Statement } from "./Statement";

const BODY =
  "Then the review flags the moves that cost you most at your goal rating, and only those get a plain explanation.";

const frames: (() => void)[] = [];

function paragraph() {
  const first = screen.getByText("Then").parentElement;
  if (!first) throw new Error("no paragraph");
  return first;
}

function words() {
  return [...paragraph().children] as HTMLElement[];
}

function lit() {
  return words().filter((word) => word.dataset.lit === "true").length;
}

function boxAt(top: number) {
  return () => ({ top, height: 200, bottom: top + 200 }) as unknown as DOMRect;
}

function scrollTo(top: number) {
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(
    boxAt(top),
  );
  act(() => {
    window.dispatchEvent(new Event("scroll"));
    frames.splice(0).forEach((run) => run());
  });
}

function reduceMotion(reduce: boolean) {
  window.matchMedia = ((query: string) =>
    ({
      matches: reduce,
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as unknown as MediaQueryList) as typeof window.matchMedia;
}

afterEach(() => {
  vi.restoreAllMocks();
  reduceMotion(false);
});

test("the paragraph reads as one sentence", () => {
  render(<Statement />);

  expect(paragraph().textContent?.trim()).toBe(BODY);
  expect(
    screen.getByRole("heading", { name: "Stockfish checks every move" }),
  ).toBeDefined();
});

test("no word is lit while the paragraph is below the lower mark, and all are once it is past the upper one", async () => {
  vi.stubGlobal("requestAnimationFrame", (run: () => void) => {
    frames.push(run);
    return frames.length;
  });
  vi.stubGlobal("innerHeight", 1000);
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(
    boxAt(900),
  );
  render(<Statement />);
  expect(lit()).toBe(0);

  scrollTo(600);
  const partway = lit();
  expect(partway).toBeGreaterThan(0);
  expect(partway).toBeLessThan(words().length);

  scrollTo(-200);
  expect(lit()).toBe(words().length);

  scrollTo(900);
  expect(lit()).toBe(0);
});

test("with reduced motion every word rests lit and scrolling changes nothing", () => {
  reduceMotion(true);
  vi.stubGlobal("innerHeight", 1000);
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(
    boxAt(900),
  );
  render(<Statement />);

  expect(lit()).toBe(words().length);

  scrollTo(950);
  expect(lit()).toBe(words().length);
});
