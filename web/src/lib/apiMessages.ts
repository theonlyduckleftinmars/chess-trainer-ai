import { generalMessage } from "@/auth/messages";
import { NETWORK_ERROR, UNAUTHORIZED } from "./api";

const byCode = new Map([
  [
    NETWORK_ERROR,
    "We couldn't reach the server. Check your connection and try again.",
  ],
  [UNAUTHORIZED, "Sign in again to continue."],
  [
    "unknown_username",
    "We couldn't find that username. Check the spelling and the site, then try again.",
  ],
  ["site_busy", "The site is busy right now. Try again in a minute."],
  ["site_unavailable", "The site isn't answering. Try again later."],
  [
    "site_bad_response",
    "The site sent something we couldn't read. Try again later.",
  ],
  ["sync_timed_out", "The import took too long. Try again."],
  ["queue_unavailable", "We couldn't start the import. Try again in a minute."],
  [
    "sync_already_running",
    "An import is already running. Wait for it to finish.",
  ],
  [
    "sync_in_progress",
    "An import is running for this site. Wait for it to finish, then try again.",
  ],
  [
    "sync_limit_reached",
    "You've reached the hourly limit for imports. Try again later.",
  ],
  ["account_not_linked", "Link an account for this site first."],
  [
    "account_not_verified",
    "Verify your Lichess account in Settings before you sync it.",
  ],
  [
    "lichess_account_mismatch",
    "You signed in to a different Lichess account than the one you linked. Sign in to Lichess as the linked account, or unlink it and link the other one.",
  ],
  [
    "lichess_state_invalid",
    "That Lichess sign-in expired or wasn't recognised. Start again.",
  ],
  [
    "account_claimed",
    "This Lichess account is already verified by another Chess Coach user.",
  ],
  [
    "verify_limit_reached",
    "You've tried to verify too many times this hour. Try again later.",
  ],
  [
    "analysis_in_progress",
    "This game is already waiting for a review or being reviewed. It updates here when it's done.",
  ],
  [
    "already_reviewed",
    "This game has already been reviewed. Open it to see the review.",
  ],
  [
    "daily_review_limit_reached",
    "You've reached today's review limit. Reviews start again tomorrow (UTC).",
  ],
  [
    "stage_locked",
    "That step isn't open yet, so those answers were not counted.",
  ],
  ["goal_needed", "Set a rating goal for that site and time control first."],
  [
    "bot_game_running",
    "A bot game is already waiting or being played. Wait for it to finish.",
  ],
  [
    "daily_bot_game_limit_reached",
    "You've reached today's limit of 5 bot games. They start again tomorrow (UTC).",
  ],
  [
    "daily_explanation_limit_reached",
    "You've reached today's limit for AI explanations. They start again tomorrow (UTC).",
  ],
  [
    "daily_puzzle_check_limit",
    "You've reached today's limit of 100 move checks. They start again tomorrow (UTC). You can still show the answer.",
  ],
  [
    "not_flagged",
    "That move is no longer one of this game's mistakes. Reload the page.",
  ],
  [
    "different_username_linked",
    "A different username is already linked for this site. Unlink it first.",
  ],
  ["invalid_request", "Check what you entered and try again."],
  ["not_found", "That was already removed. Reload the page."],
  ["rate_limited", "Too many requests. Wait a moment and try again."],
  ["internal_error", "Something went wrong on our side. Try again later."],
  ["service_unavailable", "The service is unavailable. Try again in a minute."],
]);

export function apiMessage(code: string) {
  return byCode.get(code) ?? generalMessage;
}

const reviewFailures = new Map([
  [
    "engine_unavailable",
    "The review engine isn't available right now. Try again in a few minutes.",
  ],
  ["engine_failed", "The review engine stopped partway. Try again."],
  ["position_timed_out", "One position took too long to review. Try again."],
  [
    "game_timed_out",
    "This game took too long to review. Try again in a few minutes.",
  ],
  [
    "analysis_timed_out",
    "The review took too long and was stopped. Try again.",
  ],
  ["queue_unavailable", "We couldn't start the review. Try again in a minute."],
  ["internal_error", "Something went wrong on our side. Try again later."],
]);

export function reviewFailureMessage(code: string | null) {
  return (code && reviewFailures.get(code)) ?? generalMessage;
}

const botGameFailures = new Map([
  [
    "bot_game_timed_out",
    "The game took too long and was stopped. Delete it and start another.",
  ],
  ["queue_unavailable", "We couldn't start the game. Try again in a minute."],
  ["internal_error", "Something went wrong on our side. Try again later."],
]);

export function botGameFailureMessage(code: string | null) {
  return (code && botGameFailures.get(code)) ?? generalMessage;
}

const AI_SERVICE_REASONS = new Set([
  "busy",
  "timeout",
  "rate_limited",
  "unavailable",
  "provider_error",
]);

export function explanationFallbackMessage(reason: string | null) {
  if (reason && AI_SERVICE_REASONS.has(reason)) {
    return "The AI service isn't available right now, so the explanation above is the standard one. Try again later.";
  }
  if (reason === "bad_answer" || reason?.startsWith("check_")) {
    return "The AI's answer didn't pass our checks, so the explanation above is the standard one.";
  }
  return "We couldn't get an AI explanation for this move, so the explanation above is the standard one.";
}
