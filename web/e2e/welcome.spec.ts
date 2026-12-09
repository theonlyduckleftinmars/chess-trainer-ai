import { expect, test } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const failedSync = {
  id: "00000000-0000-4000-8000-0000000000ab",
  site: "chesscom",
  status: "failed",
  imported_count: 0,
  skipped_count: 0,
  error_code: "unknown_username",
};

test("a double click on Link and import links once and asks for one sync", async ({
  page,
}) => {
  let linked: unknown[] = [];
  const account = {
    site: "chesscom",
    username: "rook_roller",
    last_synced_at: null,
  };
  const calls = await answerApi(page, {
    "GET /chess-accounts": () => ({ data: linked }),
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: { ...failedSync, status: "queued" } },
    "PUT /chess-accounts/chesscom": () => {
      linked = [account];
      return { data: account };
    },
    "POST /syncs": {
      status: 202,
      data: { ...failedSync, status: "queued", error_code: null },
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/welcome");

  await page.getByLabel("Username").fill("rook_roller");
  await page.getByRole("button", { name: "Link and import" }).dblclick();

  await expect(
    page.getByText("Waiting to import rook_roller's games from chess.com."),
  ).toBeVisible();
  await page.waitForTimeout(500);
  const writes = calls.map((call) => call.key).filter((key) => key[0] !== "G");
  expect(writes).toEqual(["PUT /chess-accounts/chesscom", "POST /syncs"]);
});

test("Change username after games were imported asks first and ends on step 1 with focus on its heading", async ({
  page,
}) => {
  let linked = true;
  const calls = await answerApi(page, {
    "GET /chess-accounts": () => ({
      data: linked
        ? [
            {
              site: "chesscom",
              username: "rook_roller",
              last_synced_at: "2026-12-01T10:00:00Z",
            },
          ]
        : [],
    }),
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: failedSync },
    "DELETE /chess-accounts/chesscom": () => {
      linked = false;
      return { data: null };
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/welcome");

  await page.getByRole("button", { name: "Change username" }).click();
  const dialog = page.getByRole("dialog", { name: "Unlink chess.com?" });
  await expect(dialog).toContainText("deletes the games imported");
  expect(calls.some((call) => call.key.startsWith("DELETE"))).toBe(false);
  await dialog.getByRole("button", { name: "Unlink" }).click();

  await expect(
    page.getByRole("heading", { name: "Step 1 of 2: Link your games" }),
  ).toBeFocused();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("Change username unlinks at once when nothing was ever imported", async ({
  page,
}) => {
  let linked = true;
  const calls = await answerApi(page, {
    "GET /chess-accounts": () => ({
      data: linked
        ? [{ site: "chesscom", username: "nobody_here", last_synced_at: null }]
        : [],
    }),
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: failedSync },
    "DELETE /chess-accounts/chesscom": () => {
      linked = false;
      return { data: null };
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/welcome");

  await page.getByRole("button", { name: "Change username" }).click();

  await expect(
    page.getByRole("heading", { name: "Step 1 of 2: Link your games" }),
  ).toBeFocused();
  expect(calls.filter((call) => call.key.startsWith("DELETE"))).toHaveLength(1);
});
