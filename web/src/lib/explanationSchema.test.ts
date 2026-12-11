import { expect, test } from "vitest";
import { explanationSchema } from "./endpoints";

const answer = {
  half_move: 9,
  text: "Nd5 lost a knight.",
  source: "llm",
  reason: null,
};

test("accepts an answer from the model and one that fell back to the template", () => {
  expect(explanationSchema.parse(answer)).toEqual(answer);
  const fallback = { ...answer, source: "template", reason: "timeout" };
  expect(explanationSchema.parse(fallback)).toEqual(fallback);
});

test("keeps markup in the text as a string, unchanged", () => {
  const text = '<img src=x onerror="alert(1)"> **bold**';
  expect(explanationSchema.parse({ ...answer, text }).text).toBe(text);
});

test.each([
  ["a source outside the two", { source: "human" }],
  ["no source", { source: undefined }],
  ["text that is not a string", { text: 5 }],
  ["no text", { text: undefined }],
  ["a half-move that is not a positive whole number", { half_move: 0 }],
  ["a fractional half-move", { half_move: 1.5 }],
  ["a reason that is not a string or null", { reason: 3 }],
  ["no reason", { reason: undefined }],
])("refuses an answer with %s", (_, change) => {
  expect(explanationSchema.safeParse({ ...answer, ...change }).success).toBe(
    false,
  );
});
