import { expect, test } from "vitest";
import { emailSent } from "./errorCode";
import { generalMessage, messageFor } from "./messages";

test("known codes have their own message", () => {
  expect(messageFor("weak_password")).toContain("12 characters");
  expect(messageFor("invalid_credentials")).not.toBe(generalMessage);
});

test.each(["", "unexpected_failure", "constructor", "__proto__", "toString"])(
  "code %j gets the general message",
  (code) => {
    expect(messageFor(code)).toBe(generalMessage);
  },
);

test("only success, the email rate limit and an existing account count as sent", () => {
  expect(emailSent(null)).toBe(true);
  expect(emailSent("over_email_send_rate_limit")).toBe(true);
  expect(emailSent("user_already_exists")).toBe(true);
  expect(emailSent("")).toBe(false);
  expect(emailSent("over_request_rate_limit")).toBe(false);
});
