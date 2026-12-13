import { afterEach, expect, test, vi } from "vitest";
import {
  LANDING_LINK_KEY,
  saveLandingLink,
  takeLandingLink,
} from "./landingLink";

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

test("saves the site and the username under one session key, as plain JSON", () => {
  saveLandingLink({ site: "lichess", username: "rook_roller" });

  expect(sessionStorage.length).toBe(1);
  expect(JSON.parse(sessionStorage.getItem(LANDING_LINK_KEY) ?? "")).toEqual({
    site: "lichess",
    username: "rook_roller",
  });
  expect(localStorage.length).toBe(0);
});

test("takes what was saved, and takes it once", () => {
  saveLandingLink({ site: "chesscom", username: "pawn-9" });

  expect(takeLandingLink()).toEqual({ site: "chesscom", username: "pawn-9" });
  expect(sessionStorage.getItem(LANDING_LINK_KEY)).toBeNull();
  expect(takeLandingLink()).toBeNull();
});

test("takes nothing when nothing was saved", () => {
  expect(takeLandingLink()).toBeNull();
});

test.each([
  ["not JSON", "{oops"],
  ["a string", '"rook"'],
  ["null", "null"],
  ["an array", '["lichess","rook_roller"]'],
  ["an unknown site", '{"site":"chess24","username":"rook_roller"}'],
  ["no site", '{"username":"rook_roller"}'],
  ["no username", '{"site":"lichess"}'],
  ["a username too short", '{"site":"lichess","username":"a"}'],
  ["a username too long", `{"site":"lichess","username":"${"x".repeat(31)}"}`],
  ["a username with a space", '{"site":"lichess","username":"rook roller"}'],
  [
    "a username that is markup",
    '{"site":"lichess","username":"<img src=x onerror=alert(1)>"}',
  ],
  ["a username that is a number", '{"site":"lichess","username":12345}'],
])("ignores %s, and still clears the key", (_, stored) => {
  sessionStorage.setItem(LANDING_LINK_KEY, stored);

  expect(takeLandingLink()).toBeNull();
  expect(sessionStorage.getItem(LANDING_LINK_KEY)).toBeNull();
});

test("keeps only the two known fields and trims the username", () => {
  sessionStorage.setItem(
    LANDING_LINK_KEY,
    '{"site":"lichess","username":"  rook_roller ","admin":true}',
  );

  expect(takeLandingLink()).toEqual({
    site: "lichess",
    username: "rook_roller",
  });
});

test("saving does not throw when the storage refuses", () => {
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new DOMException("blocked", "SecurityError");
  });

  expect(() =>
    saveLandingLink({ site: "lichess", username: "rook_roller" }),
  ).not.toThrow();
});

test.each(["getItem", "removeItem"] as const)(
  "taking gives nothing and does not throw when the storage refuses %s",
  (method) => {
    sessionStorage.setItem(
      LANDING_LINK_KEY,
      '{"site":"lichess","username":"rook_roller"}',
    );
    vi.spyOn(Storage.prototype, method).mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });

    expect(takeLandingLink()).toBeNull();
  },
);
