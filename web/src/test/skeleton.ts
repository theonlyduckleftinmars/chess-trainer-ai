import { expect } from "vitest";

export function skeletonAfter(words: HTMLElement) {
  const skeleton = words.nextElementSibling;
  expect(skeleton?.getAttribute("aria-hidden")).toBe("true");
  expect(skeleton?.textContent).toBe("");
  expect(skeleton?.outerHTML).not.toMatch(
    /animate-|transition|rounded|shadow|gradient|style=|<svg|<img/,
  );
  return skeleton as HTMLElement;
}
