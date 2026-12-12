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
])("the %s type step is a size, so a colour does not replace it", (step) => {
  expect(cn(`text-${step}`, "text-ink")).toBe(`text-${step} text-ink`);
});

test("a later type step replaces an earlier size", () => {
  expect(cn("text-sm", "text-small")).toBe("text-small");
});

test.each(["board", "tile", "btn"])(
  "the rounded-%s radius is a radius, so a later radius replaces it",
  (name) => {
    expect(cn(`rounded-${name}`, "rounded-md")).toBe("rounded-md");
  },
);
