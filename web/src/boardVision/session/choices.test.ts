import { expect, test } from "vitest";
import { SQUARES } from "../mastery";
import { choicesFor } from "./choices";

function lcg(seed: number) {
  let state = seed;
  return () => {
    state = (state * 16807) % 2147483647;
    return state / 2147483647;
  };
}

test.each(SQUARES)(
  "%s gets four different real squares including itself",
  (square) => {
    const choices = choicesFor(square, lcg(7));

    expect(choices).toHaveLength(4);
    expect(new Set(choices).size).toBe(4);
    expect(choices).toContain(square);
    for (const choice of choices) expect(SQUARES).toContain(choice);
  },
);

test("the other choices are the square's mirror images or its neighbours", () => {
  const confusable = ["h5", "a5", "h4", "a3", "b4"];

  for (let seed = 1; seed < 40; seed += 1) {
    for (const choice of choicesFor("a4", lcg(seed))) {
      if (choice !== "a4") expect(confusable).toContain(choice);
    }
  }
});

test("the right answer does not always sit in the same place", () => {
  const places = new Set<number>();
  for (let seed = 1; seed < 40; seed += 1) {
    places.add(choicesFor("e4", lcg(seed)).indexOf("e4"));
  }

  expect(places.size).toBeGreaterThan(1);
});
