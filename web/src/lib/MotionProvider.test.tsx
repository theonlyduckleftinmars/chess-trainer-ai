import { render, waitFor } from "@testing-library/react";
import { motion } from "motion/react";
import { afterEach, expect, test, vi } from "vitest";
import { MotionProvider } from "./MotionProvider";

function prefersReducedMotion() {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: true,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

function slide() {
  return (
    <motion.div
      data-testid="box"
      initial={{ x: 0 }}
      animate={{ x: 100 }}
      transition={{ duration: 60 }}
    />
  );
}

afterEach(() => vi.unstubAllGlobals());

test("a slide jumps to its end at once when the visitor asks for reduced motion", async () => {
  prefersReducedMotion();
  const view = render(<MotionProvider>{slide()}</MotionProvider>);

  await waitFor(() =>
    expect(view.getByTestId("box").style.transform).toBe("translateX(100px)"),
  );
});

test("the same slide without the provider is still on its way after 100 ms", async () => {
  prefersReducedMotion();
  const view = render(slide());

  await new Promise((resolve) => setTimeout(resolve, 100));

  expect(view.getByTestId("box").style.transform).not.toBe("translateX(100px)");
});
