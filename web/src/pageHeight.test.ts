import { readFile } from "node:fs/promises";
import { expect, test } from "vitest";

const [css, router, topBar] = await Promise.all([
  readFile("src/index.css", "utf8"),
  readFile("src/router.tsx", "utf8"),
  readFile("src/components/TopBar.tsx", "utf8"),
]);

test("the top bar height is one token, 56 pixels and 72 from 640 pixels", () => {
  expect(css).toMatch(/--top-bar-height:\s*3\.5rem;/);
  expect(css).toMatch(
    /@media \(width >= 40rem\) \{\s*:root \{\s*--top-bar-height:\s*4\.5rem;/,
  );
});

test("the top bar and the page height both read the token, and neither writes a bar height of its own", () => {
  expect(topBar).toContain("min-h-(--top-bar-height)");
  expect(topBar).not.toMatch(/min-h-14|sm:min-h-18/);
  expect(router).toContain("min-h-[calc(100lvh-var(--top-bar-height))]");
  expect(router).not.toMatch(/100lvh-\d/);
});
