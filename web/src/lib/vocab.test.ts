import { expect, test } from "vitest";
import { timeClasses, timeClassLabel } from "./vocab";

test("chess.com calls its correspondence games Daily and Lichess does not", () => {
  expect(timeClassLabel("chesscom", "correspondence")).toBe("Daily");
  expect(timeClassLabel("lichess", "correspondence")).toBe("Correspondence");
});

test.each(timeClasses.filter((timeClass) => timeClass !== "correspondence"))(
  "names %s the same on both sites",
  (timeClass) => {
    expect(timeClassLabel("chesscom", timeClass)).toBe(
      timeClassLabel("lichess", timeClass),
    );
  },
);
