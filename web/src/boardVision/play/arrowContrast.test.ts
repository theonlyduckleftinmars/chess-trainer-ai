import { readFile } from "node:fs/promises";
import { expect, test } from "vitest";

const css = await readFile("src/index.css", "utf8");
const GRAPHIC = 3;

function token(name: string) {
  const found = css.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`));
  if (!found) throw new Error(`no token ${name}`);
  return found[1]!;
}

function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const channel = parseInt(hex.slice(at, at + 2), 16) / 255;
    return channel <= 0.03928
      ? channel / 12.92
      : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}

function contrast(a: string, b: string) {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high! + 0.05) / (low! + 0.05);
}

const light = token("square-light");
const dark = token("square-dark");

test("the blue arrow for the right move reaches 3:1 on both wood squares", () => {
  expect(contrast(token("board-cobalt"), light)).toBeGreaterThanOrEqual(
    GRAPHIC,
  );
  expect(contrast(token("board-cobalt"), dark)).toBeGreaterThanOrEqual(GRAPHIC);
});

test("the red try arrow reaches 3:1 on the light wood, and on the dark wood through its white halo", () => {
  const red = token("board-try");
  const halo = token("board-label");

  expect(contrast(red, light)).toBeGreaterThanOrEqual(GRAPHIC);
  expect(contrast(halo, dark)).toBeGreaterThanOrEqual(GRAPHIC);
  expect(contrast(red, halo)).toBeGreaterThanOrEqual(GRAPHIC);
});

test("without its halo the red would not reach 3:1 on the dark wood, which is why it has one", () => {
  expect(contrast(token("board-try"), dark)).toBeLessThan(GRAPHIC);
});
