import { expect, test } from "vitest";
import { safeReturnAddress } from "./urls";

const routes = ["/", "/sign-in", "/games", "/auth/callback"];

test.each([
  "//evil.example",
  "/\\evil.example",
  "/games\\evil",
  "https://evil.example",
  "https://evil.example/games",
  "/\t/evil.example",
  "/\t/[",
  "/\n/[",
  "/%2Fevil.example",
  "/%5Cevil.example",
  "/games/../evil",
  "/nowhere",
  "/auth/callback",
  "/auth/callback#type=recovery&token_hash=placeholder",
  "/auth/./callback",
  "/auth/callback?next=/games",
  "games",
  "",
])("drops the return address %j", (value) => {
  expect(safeReturnAddress(value, routes)).toBeUndefined();
});

test("keeps a single-slash address that matches a route", () => {
  expect(safeReturnAddress("/games", routes)).toBe("/games");
  expect(safeReturnAddress("/games?page=2#top", routes)).toBe(
    "/games?page=2#top",
  );
});

test("drops a missing return address", () => {
  expect(safeReturnAddress(undefined, routes)).toBeUndefined();
});
