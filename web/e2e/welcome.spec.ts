import { expect, test, type Page } from "@playwright/test";
import { answerApi } from "./fakeApi";
import { expectReadable } from "./readable";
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

test("a site and username carried from the landing fill step 1 once, and nothing is linked until the button is pressed", async ({
  page,
}) => {
  const calls = await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.addInitScript(() =>
    sessionStorage.setItem(
      "cc-landing-link",
      JSON.stringify({ site: "lichess", username: "rook_roller" }),
    ),
  );
  await page.goto("/welcome");

  await expect(page.getByLabel("Username")).toHaveValue("rook_roller");
  await expect(page.getByRole("radio", { name: "Lichess" })).toBeChecked();
  expect(
    await page.evaluate(() => sessionStorage.getItem("cc-landing-link")),
  ).toBeNull();
  expect(calls.map((call) => call.key).filter((key) => key[0] !== "G")).toEqual(
    [],
  );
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
    page.getByRole("heading", { name: "Step 1 of 3: Link your games" }),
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
    page.getByRole("heading", { name: "Step 1 of 3: Link your games" }),
  ).toBeFocused();
  expect(calls.filter((call) => call.key.startsWith("DELETE"))).toHaveLength(1);
});

const PHONE = 320;

async function openFirstStep(page: Page, width: number) {
  await page.setViewportSize({ width, height: 800 });
  await answerApi(page, {
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/welcome");
  await expect(
    page.getByRole("heading", { name: "Step 1 of 3: Link your games" }),
  ).toBeVisible();
  return page.locator("main ol > li");
}

for (const width of [PHONE, 375, 639, 640, 1280]) {
  test(`the stepper shows three steps, is readable, never scrolls sideways and keeps its text inside under WCAG text spacing, at ${width} pixels`, async ({
    page,
  }) => {
    const steps = await openFirstStep(page, width);
    await expect(steps).toHaveCount(3);
    await expectReadable(page.locator("main"));

    const spots = await steps.evaluateAll((items) =>
      items.map((item) => {
        const { left, top } = item.getBoundingClientRect();
        return { left, top };
      }),
    );
    if (width < 640) {
      expect(new Set(spots.map((spot) => spot.left)).size).toBe(1);
      expect(spots[0].top).toBeLessThan(spots[1].top);
      expect(spots[1].top).toBeLessThan(spots[2].top);
    } else {
      expect(new Set(spots.map((spot) => spot.top)).size).toBe(1);
    }

    const problems = await page.evaluate(() => {
      const root = document.documentElement;
      const found: string[] = [];
      if (root.scrollWidth > root.clientWidth) found.push("the page scrolls");
      for (const el of document.querySelectorAll<HTMLElement>("main ol *")) {
        const size = parseFloat(getComputedStyle(el).fontSize);
        el.style.setProperty("letter-spacing", `${size * 0.12}px`, "important");
        el.style.setProperty("word-spacing", `${size * 0.16}px`, "important");
        el.style.setProperty("line-height", "1.5", "important");
      }
      for (const item of document.querySelectorAll("main ol > li")) {
        const box = item.getBoundingClientRect();
        for (const el of item.querySelectorAll("*")) {
          const inner = el.getBoundingClientRect();
          if (
            inner.right > box.right + 0.5 ||
            inner.bottom > box.bottom + 0.5
          ) {
            found.push(`${el.textContent?.trim()} leaves its step`);
          }
        }
      }
      if (root.scrollWidth > root.clientWidth) {
        found.push("the page scrolls with text spacing");
      }
      return found;
    });
    expect(problems).toEqual([]);
  });
}

test("Skip for now moves to step 2 with focus on its heading, step 1 shown as skipped and never as done", async ({
  page,
}) => {
  await openFirstStep(page, PHONE);

  await page.getByRole("button", { name: "Skip for now" }).click();

  await expect(
    page.getByRole("heading", { name: "Step 2 of 3: Set a goal" }),
  ).toBeFocused();
  const steps = page.locator("main ol > li");
  await expect(steps.nth(0)).toContainText("Skipped");
  await expect(steps.nth(0)).not.toContainText("Done");
  await expect(steps.nth(1)).toHaveAttribute("aria-current", "step");
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
});
