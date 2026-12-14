import { focusManager } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { chesscomAccount, fakeServer, reply } from "@/test/fakeServer";
import { click, mainNav, renderAt, session } from "@/test/helpers";
import { STEPS, Steps, stepHeading, type StepState } from "./Steps";

afterEach(() => {
  focusManager.setFocused(undefined);
});

const items = (container: HTMLElement) =>
  Array.from(container.querySelectorAll("ol > li"));

function drawn(states: StepState[]) {
  const { container } = render(<Steps states={states} />);
  return container;
}

test("is a plain ordered list of the three steps, each with its one line, and not a navigation", () => {
  const container = drawn(["current", "later", "later"]);

  const list = container.querySelector("ol");
  expect(list?.closest("nav")).toBeNull();
  expect(list?.querySelectorAll("a, button, [role='button']")).toHaveLength(0);
  expect(items(container).map((item) => item.textContent)).toEqual([
    "1Link your gamesWe'll import your newest rated games.",
    "2Set a goalYour goal decides which mistakes we point out.",
    "3First reviewsWe review your newest games. This takes a few minutes.",
  ]);
});

test("marks the current step with aria-current and no other", () => {
  const container = drawn(["done", "current", "later"]);

  expect(
    items(container).map((item) => item.getAttribute("aria-current")),
  ).toEqual([null, "step", null]);
});

test("a done step shows a Check and the word Done, and a skipped step shows neither", () => {
  const container = drawn(["skipped", "current", "later"]);
  const [skipped] = items(container);
  expect(skipped.textContent).toContain("Skipped");
  expect(skipped.textContent).not.toContain("Done");
  expect(skipped.querySelector("svg")).toBeNull();

  const done = items(drawn(["done", "current", "later"]))[0];
  expect(done.textContent).toContain("Done");
  expect(done.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
});

test("uses the cobalt accent on the current step only", () => {
  const container = drawn(["done", "current", "later"]);

  expect(
    items(container).map((item) => item.querySelector(".text-cobalt") !== null),
  ).toEqual([false, true, false]);
});

test("the step numbers are mono at title size, and nothing in the list is heavier than 600 or condensed", () => {
  const container = drawn(["done", "current", "later"]);

  for (const number of container.querySelectorAll(
    "ol > li > span:first-child",
  )) {
    expect(number.className).toContain("font-mono");
    expect(number.className).toContain("text-title");
  }
  const classes = container.querySelector("ol")?.innerHTML ?? "";
  expect(classes).not.toMatch(
    /font-(?:bold|extrabold|black|\[\d+\])|font-stretch/,
  );
  expect(container.querySelector("ol")?.getAttribute("role")).toBe("list");
});

test("the heading's step count is the number of steps shown", () => {
  expect(stepHeading(1)).toBe("Step 1 of 3: Link your games");
  expect(stepHeading(2)).toBe("Step 2 of 3: Set a goal");
  expect(STEPS).toHaveLength(3);
});

test("the welcome page shows all three steps with step 1 current, then step 2 current with step 1 skipped", async () => {
  fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });
  await renderAt("/welcome", session);
  await screen.findByRole("heading", { name: stepHeading(1) });

  let steps = Array.from(document.querySelectorAll("main ol > li"));
  expect(steps).toHaveLength(3);
  expect(steps.map((item) => item.getAttribute("aria-current"))).toEqual([
    "step",
    null,
    null,
  ]);

  click("Skip for now");
  await screen.findByRole("heading", { name: stepHeading(2) });

  steps = Array.from(document.querySelectorAll("main ol > li"));
  expect(steps.map((item) => item.getAttribute("aria-current"))).toEqual([
    null,
    "step",
    null,
  ]);
  expect(steps[0].textContent).toContain("Skipped");
  expect(steps[0].textContent).not.toContain("Done");
  expect(mainNav("wide")).toBeDefined();
  expect(mainNav("phone")).toBeDefined();
});

test("with an account linked, the welcome page shows step 1 as done", async () => {
  fakeServer({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "GET /goals": () => reply([]),
    "GET /syncs/latest": () => reply(null),
  });
  await renderAt("/welcome", session);
  await screen.findByRole("heading", { name: stepHeading(2) });

  await waitFor(() =>
    expect(document.querySelector("main ol > li")?.textContent).toContain(
      "Done",
    ),
  );
  expect(document.querySelector("main ol > li svg")).not.toBeNull();
});
