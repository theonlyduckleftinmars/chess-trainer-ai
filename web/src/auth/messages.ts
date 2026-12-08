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
    "Too many attempts. Wait a few minutes, then try again.",
  ],
]);

export function messageFor(code: string) {
  return byCode.get(code) ?? generalMessage;
}

export const signUpSent =
  "Open the link in the email we sent to finish creating your account.";
export const forgotPasswordSent =
  "If that email has an account, we sent a link.";
export const resendSent = "We sent it again. Check your email.";
