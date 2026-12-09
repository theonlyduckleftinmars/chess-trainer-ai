import { expect, test } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { answerAuth, goalsFor, holdRequest, seed, signInAs } from "./signedIn";

test("Escape pressed twice does not close the delete dialog while the deletion runs", async ({
  page,
}) => {
  const calls = await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": (_body, token) => ({ data: goalsFor(token) }),
  });
  const answerDelete = await holdRequest(
    page,
    calls,
    "DELETE",
    "/account",
    null,
  );
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/settings");
  await page.getByRole("button", { name: "Delete my account" }).click();
  const dialog = page.getByRole("dialog", { name: "Delete your account?" });
  await dialog.getByLabel("Type DELETE to confirm").fill("DELETE");
  await dialog.getByRole("button", { name: "Delete my account" }).click();
  await expect(
    dialog.getByRole("button", { name: "Deleting..." }),
  ).toBeDisabled();

  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");

  await expect(dialog).toBeVisible();
  answerDelete();
  await expect(
    page.getByText("Your account and data were deleted."),
  ).toBeVisible();
});

test("confirming Unlink from the keyboard leaves the focus on the Chess accounts heading", async ({
  page,
}) => {
  let linked = true;
  await answerApi(page, {
    "GET /chess-accounts": () => ({
      data: linked
        ? [{ site: "chesscom", username: "rook_roller", last_synced_at: null }]
        : [],
    }),
    "GET /goals": { data: [] },
    "DELETE /chess-accounts/chesscom": () => {
      linked = false;
      return { data: null };
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/settings");
  await page.getByRole("button", { name: "Unlink chess.com" }).focus();

  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("dialog", { name: "Unlink chess.com?" }),
  ).toBeVisible();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");

  await expect(page.getByLabel("chess.com username")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Chess accounts" }),
  ).toBeFocused();
});
