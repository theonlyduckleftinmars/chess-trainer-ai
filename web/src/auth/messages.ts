import { UNREACHABLE } from "./errorCode";

export const generalMessage =
  "Something went wrong. Check your connection and try again.";

const byCode = new Map([
  ["invalid_credentials", "Wrong email or password."],
  ["email_not_confirmed", "Confirm your email first."],
  [
    "weak_password",
    "That password is too weak. Use at least 12 characters, such as a few random words.",
  ],
  [
    "email_address_invalid",
    "That email address can't be used. Try a different one.",
  ],
  ["signup_disabled", "Sign-ups are closed right now. Try again later."],
  [
    "over_request_rate_limit",
    "Too many tries. Wait a few minutes and try again.",
  ],
  ["otp_expired", "This link has expired or was already used."],
  ["same_password", "That's your current password. Choose a different one."],
  ["reauthentication_needed", "This link has expired."],
  ["current_password_required", "This link has expired."],
  ["session_not_found", "This link has expired."],
]);

export function messageFor(code: string) {
  return byCode.get(code) ?? generalMessage;
}

const unreachable = "We couldn't reach the sign-in service.";

export function linkMessageFor(code: string) {
  return code === UNREACHABLE ? unreachable : messageFor(code);
}

export const openLinkAgain = "Open the link in your email again.";
export const emailConfirmed = "Your email is confirmed. Sign in to continue.";
export const confirmationLinkSent =
  "If that email needs confirming, we sent a link.";
export const notAskedFor = "If you didn't ask for this, close this page.";
export const passwordChanged = "Password changed";

export const signUpSent =
  "Open the link in the email we sent to finish creating your account.";
export const forgotPasswordSent =
  "If that email has an account, we sent a link.";
export const resendSent = "We sent it again. Check your email.";
