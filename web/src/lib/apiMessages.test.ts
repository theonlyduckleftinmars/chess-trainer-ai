import { expect, test } from "vitest";
import { generalMessage } from "@/auth/messages";
import {
  apiMessage,
  botGameFailureMessage,
  reviewFailureMessage,
} from "./apiMessages";

test.each([
  ["analysis_in_progress", "This game is already waiting for a review"],
  ["already_reviewed", "This game has already been reviewed. Open it"],
  [
    "daily_review_limit_reached",
    "You've reached today's review limit. Reviews start again tomorrow (UTC).",
  ],
  ["goal_needed", "Set a rating goal for that site and time control first."],
  ["bot_game_running", "A bot game is already waiting or being played."],
  [
    "daily_bot_game_limit_reached",
    "You've reached today's limit of 5 bot games. They start again tomorrow (UTC).",
  ],
  ["invalid_cursor", "We couldn't load more games. Reload the page"],
  ["not_found", "That was already removed. Reload the page."],
  ["rate_limited", "Too many requests. Wait a moment and try again."],
  ["service_unavailable", "The service is unavailable. Try again in a minute."],
  ["sync_already_running", "An import is already running."],
  ["sync_limit_reached", "You've reached the hourly limit for imports."],
])("the %s answer says what to do", (code, start) => {
  expect(apiMessage(code)).toContain(start);
});

test("an answer nobody planned for gets the general message", () => {
  expect(apiMessage("something_new")).toBe(generalMessage);
});

test.each([
  ["engine_unavailable", "The review engine isn't available right now."],
  ["engine_failed", "The review engine stopped partway. Try again."],
  ["position_timed_out", "One position took too long to review. Try again."],
  ["game_timed_out", "This game took too long to review."],
  ["analysis_timed_out", "The review took too long and was stopped."],
  ["queue_unavailable", "We couldn't start the review."],
  ["internal_error", "Something went wrong on our side."],
])("a review that failed with %s says what to do", (code, start) => {
  expect(reviewFailureMessage(code)).toContain(start);
});

test("a failed review with no code or a new one gets the general message", () => {
  expect(reviewFailureMessage(null)).toBe(generalMessage);
  expect(reviewFailureMessage("something_new")).toBe(generalMessage);
});

test.each([
  ["bot_game_timed_out", "The game took too long and was stopped."],
  ["queue_unavailable", "We couldn't start the game."],
  ["internal_error", "Something went wrong on our side."],
])("a bot game that failed with %s says what to do", (code, start) => {
  expect(botGameFailureMessage(code)).toContain(start);
});

test("a failed bot game with no code or a new one gets the general message", () => {
  expect(botGameFailureMessage(null)).toBe(generalMessage);
  expect(botGameFailureMessage("something_new")).toBe(generalMessage);
});
