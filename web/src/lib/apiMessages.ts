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
