import { expect, test } from "vitest";
import { cn } from "./utils";

test.each([
  "display",
  "headline",
  "title",
  "card-title",
  "body",
  "small",
  "label",
  "statement",
])("cn keeps the %s type size beside a text colour", (step) => {
  expect(cn(`text-${step}`, "text-ink")).toBe(`text-${step} text-ink`);
});

test("a later text size replaces an earlier one, in the theme scale or outside it", () => {
  expect(cn("text-headline", "text-[clamp(3rem,8vw,6rem)]")).toBe(
    "text-[clamp(3rem,8vw,6rem)]",
  );
  expect(cn("text-small", "text-title")).toBe("text-title");
  expect(cn("text-sm", "text-small")).toBe("text-small");
});

test.each(["board", "tile", "btn"])(
  "the rounded-%s radius is a radius, so a later radius replaces it",
  (name) => {
    expect(cn(`rounded-${name}`, "rounded-md")).toBe("rounded-md");
  },
);
