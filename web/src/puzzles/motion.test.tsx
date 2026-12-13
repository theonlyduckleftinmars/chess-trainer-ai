import { render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { MotionProvider, useMoves } from "@/lib/MotionProvider";
import { Settle } from "./motion";

const original = window.matchMedia;

afterEach(() => {
  window.matchMedia = original;
});

function reduceMotion(reduce: boolean) {
  window.matchMedia = ((query: string) => ({
    matches: reduce,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  })) as unknown as typeof window.matchMedia;
}

function Probe() {
  return <p>{useMoves() ? "moves" : "still"}</p>;
}

function later(content: React.ReactNode) {
  return <MotionProvider>{content}</MotionProvider>;
}

test("before Motion has loaded nothing starts hidden, so a failed load can never hide a panel", () => {
  const view = render(later(<Settle rise={8}>Not quite.</Settle>));

  expect(view.getByText("Not quite.").style.opacity).not.toBe("0");
});

test("once Motion has loaded a panel settles in from transparent", async () => {
  const view = render(later(<Probe />));
  await screen.findByText("moves");

  view.rerender(later(<Settle rise={8}>Not quite.</Settle>));

  expect(view.getByText("Not quite.").style.opacity).toBe("0");
});

test("with reduced motion a panel is there at once, even when Motion has loaded", async () => {
  reduceMotion(true);
  const view = render(later(<Probe />));
  await screen.findByText("still");
  await new Promise((resolve) => setTimeout(resolve, 50));

  view.rerender(later(<Settle rise={8}>Not quite.</Settle>));

  expect(view.getByText("Not quite.").style.opacity).not.toBe("0");
});
