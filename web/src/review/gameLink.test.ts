import { describe, expect, test } from "vitest";
import { originalGameUrl } from "./gameLink";

describe("the link to the original game", () => {
  test.each([
    ["live-123", "https://www.chess.com/game/live/123"],
    [
      "daily-98765432109876543210",
      "https://www.chess.com/game/daily/98765432109876543210",
    ],
  ])("builds a chess.com address from %s", (id, url) => {
    expect(originalGameUrl("chesscom", id)).toBe(url);
  });

  test.each(["AbCd1234", "12345678", "zzzzzzzz"])(
    "builds a Lichess address from %s",
    (id) => {
      expect(originalGameUrl("lichess", id)).toBe(`https://lichess.org/${id}`);
    },
  );

  test.each([
    "",
    "live-",
    "live-abc",
    "live-123456789012345678901",
    "live--1",
    "live-1 ",
    "live-1\n",
    "Live-1",
    "blitz-1",
    "123",
    "live-1/../x",
    "live-1?x=1",
    "live-1#x",
    "live-１２３",
    "https://www.chess.com/game/live/123",
    "https://evil.example/live-1",
    "//evil.example",
    "javascript:alert(1)",
    "../account/export",
    "AbCd1234",
  ])("builds no chess.com address from %j", (id) => {
    expect(originalGameUrl("chesscom", id)).toBeNull();
  });

  test.each([
    "",
    "AbCd123",
    "AbCd12345",
    "AbCd123 ",
    "AbCd123\n",
    "AbCd123/",
    "AbCd/123",
    "../AbCd12",
    "AbCd12-3",
    "AbCd123é",
    "ＡｂＣｄ１２３４",
    "live-123",
    "javascript:alert(1)",
    "https://evil.example",
    "//evil.exa",
  ])("builds no Lichess address from %j", (id) => {
    expect(originalGameUrl("lichess", id)).toBeNull();
  });
});
