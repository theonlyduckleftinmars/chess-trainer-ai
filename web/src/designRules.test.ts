import { expect, test } from "vitest";

const BOARD_FILES = ["./review/Board.tsx"];
const COLOUR_LITERAL =
  /#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(|\b(?:bg|text|border|ring|outline|fill|stroke|from|via|to|divide|decoration|shadow|accent|caret)-(?:white|black|(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3})\b/i;
const DARK_UTILITY = /(?:^|[\s"'`:])dark:/;

const sources = Object.entries(
  import.meta.glob<string>("./**/*.{ts,tsx,css}", {
    query: "?raw",
    import: "default",
    eager: true,
  }),
).filter(([path]) => !/\.test\.tsx?$|^\.\/test\//.test(path));

const without = (...paths: string[]) =>
  sources.filter(([path]) => !paths.includes(path));

function offenders(files: typeof sources, pattern: RegExp) {
  return files.filter(([, text]) => pattern.test(text)).map(([path]) => path);
}

test("the themes come from the tokens alone, so no file uses a dark: utility", () => {
  expect(sources.length).toBeGreaterThan(50);
  expect(offenders(sources, DARK_UTILITY)).toEqual([]);
});

test("a colour is written only in index.css and the board's constants", () => {
  expect(
    offenders(without("./index.css", ...BOARD_FILES), COLOUR_LITERAL),
  ).toEqual([]);
});
