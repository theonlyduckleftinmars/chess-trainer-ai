import { render } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { CurrentBar } from "./CurrentBar";

const seen: unknown[] = [];

vi.mock("motion/react", () => ({
  m: {
    span: ({ transition }: { transition: unknown }) => {
      seen.push(transition);
      return <span data-current-bar="" />;
    },
  },
}));

function prefersReducedMotion(reduce: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: reduce,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

afterEach(() => {
  seen.length = 0;
  vi.unstubAllGlobals();
});

test("the bar slides on a spring with no bounce, over 0.42 seconds, when motion is welcome", () => {
  prefersReducedMotion(false);

  render(<CurrentBar group="bar" className="top-0" />);

  expect(seen.at(-1)).toEqual({ type: "spring", bounce: 0, duration: 0.42 });
});

test("the bar jumps to the current tab with no animation when the visitor asks for reduced motion", () => {
  prefersReducedMotion(true);

  render(<CurrentBar group="bar" className="top-0" />);

  expect(seen.at(-1)).toEqual({ duration: 0 });
});
