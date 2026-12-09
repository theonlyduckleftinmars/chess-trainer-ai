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

for (const dialogCase of [
  {
    open: "Unlink chess.com",
    title: "Unlink chess.com?",
    confirm: "Unlink",
    working: "Unlinking...",
    method: "DELETE",
    path: "/chess-accounts/chesscom",
  },
  {
    open: "Delete my account",
    title: "Delete your account?",
    confirm: "Delete my account",
    working: "Deleting...",
    method: "DELETE",
    path: "/account",
  },
]) {
  test(`the focus stays in the ${dialogCase.title} dialog while its confirm button works`, async ({
    page,
  }) => {
    const calls = await answerApi(page, {
      "GET /chess-accounts": {
        data: [
          { site: "chesscom", username: "rook_roller", last_synced_at: null },
        ],
      },
      "GET /goals": { data: [] },
    });
    const answer = await holdRequest(
      page,
      calls,
      dialogCase.method,
      dialogCase.path,
      null,
    );
    await answerAuth(page, signInAs("a"));
    await seed(page, "a");
    await page.goto("/settings");
    await page.getByRole("button", { name: dialogCase.open }).click();
    const dialog = page.getByRole("dialog", { name: dialogCase.title });
    const typed = dialog.getByLabel("Type DELETE to confirm");
    if (await typed.count()) await typed.fill("DELETE");
    const confirm = dialog.getByRole("button", { name: dialogCase.confirm });
    await confirm.focus();

    await page.keyboard.press("Enter");

    await expect(
      dialog.getByRole("button", { name: dialogCase.working }),
    ).toBeDisabled();
    await expect
      .poll(() =>
        page.evaluate(() => document.activeElement?.closest("dialog") !== null),
      )
      .toBe(true);
    answer();
  });
}
