import { expect, test } from "vitest";
import { cn } from "./utils";

test.each(["display", "headline", "title", "card-title", "body", "small"])(
  "cn keeps the %s type size beside a text colour",
  (size) => {
    expect(cn(`text-${size}`, "text-ink")).toBe(`text-${size} text-ink`);
  },
);

test("a later text size replaces an earlier one, in the theme scale or outside it", () => {
  expect(cn("text-headline", "text-[clamp(3rem,8vw,6rem)]")).toBe(
    "text-[clamp(3rem,8vw,6rem)]",
  );
  expect(cn("text-small", "text-title")).toBe("text-title");
});
