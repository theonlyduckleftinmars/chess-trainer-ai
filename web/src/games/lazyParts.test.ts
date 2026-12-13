import { expect, test } from "vitest";

const LAZY = ["./NextThumbnail.tsx", "./PuzzleCounts.tsx"];
const HEAVY =
  /from "(?:react-chessboard|chess\.js|@\/review\/position|@\/lib\/puzzles)"/;

const sources = Object.entries(
  import.meta.glob<string>("./*.{ts,tsx}", {
    query: "?raw",
    import: "default",
    eager: true,
  }),
).filter(([path]) => !/\.test\.tsx?$/.test(path));

test("the games page keeps the chess board and the chess rules out of the first download", () => {
  expect(sources.length).toBeGreaterThan(10);
  const eager = sources.filter(([path]) => !LAZY.includes(path));

  expect(
    eager.filter(([, text]) => HEAVY.test(text)).map(([path]) => path),
  ).toEqual([]);
});

test("the thumbnail board and the puzzle counts are the parts that carry them, and load on demand", () => {
  const byPath = Object.fromEntries(sources);

  expect(HEAVY.test(byPath["./NextThumbnail.tsx"])).toBe(true);
  expect(HEAVY.test(byPath["./PuzzleCounts.tsx"])).toBe(true);
  expect(byPath["./NextCard.tsx"]).toContain('import("./NextThumbnail")');
  expect(byPath["./PuzzlesCard.tsx"]).toContain('import("./PuzzleCounts")');
});
