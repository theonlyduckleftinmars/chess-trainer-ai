import { expect, test } from "vitest";
import { generalMessage } from "@/auth/messages";
import {
  apiMessage,
  botGameFailureMessage,
  explanationFallbackMessage,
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
  [
    "daily_explanation_limit_reached",
    "You've reached today's limit for AI explanations. They start again tomorrow (UTC).",
  ],
  ["not_flagged", "That move is no longer one of this game's mistakes."],
  ["account_not_linked", "Link an account for this site first."],
  ["site_busy", "The site is busy right now. Try again in a minute."],
  ["site_unavailable", "The site isn't answering. Try again later."],
  [
    "account_not_verified",
    "Verify your Lichess account in Settings before you sync it.",
  ],
  [
    "lichess_account_mismatch",
    "You signed in to a different Lichess account than the one you linked.",
  ],
  [
    "lichess_state_invalid",
    "That Lichess sign-in expired or wasn't recognised. Start again from Settings.",
  ],
  [
    "account_claimed",
    "This Lichess account is already verified by another Chess Coach user.",
  ],
  [
    "verify_limit_reached",
    "You've tried to verify too many times this hour. Try again later.",
  ],
  ["not_found", "That was already removed. Reload the page."],
  ["rate_limited", "Too many requests. Wait a moment and try again."],
  ["service_unavailable", "The service is unavailable. Try again in a minute."],
  ["sync_already_running", "An import is already running."],
  ["sync_limit_reached", "You've reached the hourly limit for imports."],
])("the %s answer says what to do", (code, start) => {
  expect(apiMessage(code)).toContain(start);
});

const VERIFY_CODES = [
  "account_not_verified",
  "lichess_state_invalid",
  "lichess_account_mismatch",
  "account_claimed",
  "account_not_linked",
  "site_busy",
  "site_unavailable",
  "verify_limit_reached",
];

test.each(VERIFY_CODES)(
  "the %s answer has its own plain words and never shows the code",
  (code) => {
    const message = apiMessage(code);

    expect(message).not.toBe(generalMessage);
    expect(message).not.toContain(code);
    expect(message).not.toMatch(/_/);
    expect(message.endsWith(".")).toBe(true);
  },
);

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

test.each([
  ["timeout", "The AI service isn't available right now"],
  ["busy", "The AI service isn't available right now"],
  ["rate_limited", "The AI service isn't available right now"],
  ["unavailable", "The AI service isn't available right now"],
  ["provider_error", "The AI service isn't available right now"],
  ["bad_answer", "The AI's answer didn't pass our checks"],
  ["check_number", "The AI's answer didn't pass our checks"],
  ["no_provider", "We couldn't get an AI explanation"],
  [null, "We couldn't get an AI explanation"],
  ["something_new", "We couldn't get an AI explanation"],
])("an explanation that fell back for %s says why", (reason, start) => {
  expect(explanationFallbackMessage(reason)).toContain(start);
  expect(explanationFallbackMessage(reason)).toContain("standard one");
});
