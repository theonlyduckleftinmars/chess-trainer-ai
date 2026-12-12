import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { aGame, failure, page } from "@/test/fakeServer";
import { gamesBackend, openGames } from "@/test/gamesServer";
import { click } from "@/test/helpers";

function rows() {
  return within(screen.getByRole("region", { name: "Games" })).getAllByRole(
    "listitem",
  );
}

const SLOTS = [
  [{ analysis_status: "none" }, "Not reviewed"],
  [{ analysis_status: "queued" }, "Waiting for review"],
  [{ analysis_status: "running" }, "Reviewing…"],
  [
    { analysis_status: "failed", analysis_error: "engine_failed" },
    "Review failed.",
  ],
] as const;

test("the four statuses share one slot: a still icon assistive technology skips, then the words", async () => {
  gamesBackend({
    "GET /games": () => page(SLOTS.map(([overrides]) => aGame(overrides))),
  });
  await openGames();
  const region = within(screen.getByRole("region", { name: "Games" }));

  const slots = SLOTS.map(([, words]) => region.getByText(words));

  slots.forEach((slot, index) => {
    expect(slot.tagName).toBe("P");
    expect(slot.textContent).toBe(SLOTS[index][1]);
    const icons = slot.querySelectorAll("svg");
    expect(icons).toHaveLength(1);
    expect(icons[0].getAttribute("aria-hidden")).toBe("true");
    expect(slot.outerHTML).not.toMatch(/animate-|rounded|bg-current|rotate-45/);
  });
  const structure = slots.map((slot) =>
    [...slot.classList].filter((name) => !/^(text|font)-/.test(name)).join(" "),
  );
  expect(new Set(structure).size).toBe(1);
});

test("only the failed status is in the correction colour", async () => {
  gamesBackend({
    "GET /games": () => page(SLOTS.map(([overrides]) => aGame(overrides))),
  });
  await openGames();

  const coloured = SLOTS.filter(([, words]) =>
    within(screen.getByRole("region", { name: "Games" }))
      .getByText(words)
      .classList.contains("text-destructive"),
  ).map(([, words]) => words);

  expect(coloured).toEqual(["Review failed."]);
});

test("the failure reason sits on the note line, not in the status slot", async () => {
  gamesBackend({
    "GET /games": () =>
      page([
        aGame({ analysis_status: "failed", analysis_error: "engine_failed" }),
      ]),
  });
  await openGames();

  const slot = within(rows()[0]).getByText("Review failed.");
  const reason = within(rows()[0]).getByText(
    "The review engine stopped partway. Try again.",
  );

  expect(slot.contains(reason)).toBe(false);
  expect(reason.parentElement?.tagName).toBe("DIV");
  expect(reason.parentElement?.parentElement).toBe(rows()[0]);
});

test("a refused Try again stacks its notice under the failure reason in the same note", async () => {
  const game = aGame({
    analysis_status: "failed",
    analysis_error: "game_timed_out",
  });
  gamesBackend({
    "GET /games": () => page([game]),
    [`POST /games/${game.id}/analysis`]: () =>
      failure(500, "internal_error", "req-retry"),
  });
  await openGames();

  click("Try again: Won as White, Rapid, 850 vs 872, Dec 7");

  const alert = await screen.findByRole("alert");
  const reason = within(rows()[0]).getByText(
    "This game took too long to review. Try again in a few minutes.",
  );
  expect(reason.parentElement).toBe(alert.parentElement);
  expect(reason.compareDocumentPosition(alert)).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
});

test("the review limit line stacks under the failure reason in the same note", async () => {
  const game = aGame({
    analysis_status: "failed",
    analysis_error: "game_timed_out",
  });
  gamesBackend({
    "GET /games": () => page([game]),
    [`POST /games/${game.id}/analysis`]: () =>
      failure(429, "daily_review_limit_reached"),
  });
  await openGames();

  click("Try again: Won as White, Rapid, 850 vs 872, Dec 7");

  const limit = await within(rows()[0]).findByText(
    "You've reached today's review limit. Reviews start again tomorrow (UTC).",
  );
  const reason = within(rows()[0]).getByText(
    "This game took too long to review. Try again in a few minutes.",
  );
  expect(reason.parentElement).toBe(limit.parentElement);
  expect(reason.compareDocumentPosition(limit)).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
});
