import { expect, test, type Page } from "@playwright/test";
import type { Progress } from "../src/boardVision/mastery";
import { answerBoardVision, unlocking } from "./boardVisionProgress";
import { answerApi } from "./fakeApi";
import { expectNoViolations, watchForViolations } from "./policy";
import { aBatch } from "./puzzlesData";
import { expectReadable } from "./readable";
import { BAR } from "./shell";
import { answerAuth, seed, signInAs } from "./signedIn";

const TARGET = 44;
const SIZES = [
  ["a desktop", 1280, 900],
  ["a phone", 390, 844],
] as const;

async function open(
  page: Page,
  path: string,
  width: number,
  height: number,
  progress?: Progress,
) {
  await page.setViewportSize({ width, height });
  const boardVision = answerBoardVision(progress);
  await answerApi(page, {
    "GET /puzzles": { data: aBatch() },
    "GET /chess-accounts": { data: [] },
    "GET /goals": { data: [] },
    ...boardVision.answers,
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeAttached();
  await page.evaluate(() => document.fonts.ready);
  return boardVision;
}

for (const [where, width, height] of SIZES) {
  test(`the hub shows a new learner the first step, its map, key and path, on ${where}`, async ({
    page,
  }) => {
    await open(page, "/board-vision", width, height);

    await expect(
      page.getByRole("heading", { level: 1, name: "Board vision" }),
    ).toHaveCount(1);
    await expect(page.getByRole("heading", { level: 2 })).toHaveText([
      "Find the square, White's side",
      "Your path",
    ]);
    await expect(page.getByText("Step 1 of 5")).toBeVisible();
    await expect(page.getByText("0 of 64 squares mastered")).toBeVisible();
    await expect(
      page.getByRole("img", {
        name: "Mastery map, seen from White's side: 0 mastered, 0 known, 0 learning, 64 new.",
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("list", { name: "Key" }).getByRole("listitem"),
    ).toHaveText(["New64", "Learning0", "Known0", "Mastered0"]);
    await expect(page.getByText("Nothing due for review yet.")).toBeVisible();
    await expect(page.getByText("20 prompts. No clock.")).toBeVisible();
    await expect(page.getByText(/coming soon/i)).toHaveCount(0);

    const steps = page.locator("main ol > li");
    await expect(steps).toHaveCount(5);
    await expect(page.locator("[aria-current='step']")).toHaveCount(1);
    await expect(steps.first()).toHaveAttribute("aria-current", "step");
    await expect(steps.first()).toContainText("You are here.");
    await expect(steps.nth(1)).toContainText("Opens after step 1.");
    await expect(steps.nth(1)).toContainText("Locked");
    await expect(steps.nth(4)).toContainText("Opens after step 4.");
  });

  test(`the hub loads under the content security policy, with the map drawn in SVG and no data URI, on ${where}`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    await open(page, "/board-vision", width, height);

    const facts = await page.evaluate(() => ({
      dataUris: document.querySelectorAll("[src^='data:'], [href^='data:']")
        .length,
      squares: document.querySelectorAll("main svg[role='img'] rect").length,
    }));

    expect(facts).toEqual({ dataUris: 0, squares: 33 });
    await expectNoViolations(page, violations);
  });

  test(`the Train tab is current on the hub, and its two sections link to each other, on ${where}`, async ({
    page,
  }) => {
    await open(page, "/board-vision", width, height);

    const nav =
      width >= 1024
        ? page.getByRole("banner").getByRole("navigation", { name: "Main" })
        : page.locator(BAR);
    await expect(nav.getByRole("link", { name: "Train" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await expect(nav.getByRole("link", { name: "Games" })).not.toHaveAttribute(
      "aria-current",
    );
    const sections = page.getByRole("navigation", { name: "Train sections" });
    await expect(
      sections.getByRole("link", { name: "Board vision" }),
    ).toHaveAttribute("aria-current", "page");
    await expect(
      sections.getByRole("link", { name: "Puzzles" }),
    ).not.toHaveAttribute("aria-current");

    await sections.getByRole("link", { name: "Puzzles" }).click();

    await expect(page).toHaveURL(/\/puzzles$/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Practice puzzles" }),
    ).toHaveCount(1);
    await expect(nav.getByRole("link", { name: "Train" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await expect(
      sections.getByRole("link", { name: "Puzzles" }),
    ).toHaveAttribute("aria-current", "page");

    await sections.getByRole("link", { name: "Board vision" }).click();

    await expect(page).toHaveURL(/\/board-vision$/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Board vision" }),
    ).toHaveCount(1);
  });

  test(`every link on the hub is at least 44 pixels tall, on ${where}`, async ({
    page,
  }) => {
    await open(page, "/board-vision", width, height);

    const links = page
      .locator(`header, main, ${BAR}`)
      .getByRole("link")
      .filter({ visible: true });
    const heights = await links.evaluateAll((nodes) =>
      nodes.map((node) => [
        node.textContent?.trim() ?? "",
        node.getBoundingClientRect().height,
      ]),
    );

    expect(heights.length).toBeGreaterThan(5);
    for (const [name, height] of heights) {
      expect([name, (height as number) >= TARGET]).toEqual([name, true]);
    }
  });

  test(`the text on the hub is readable against its backdrop, on ${where}`, async ({
    page,
  }) => {
    await open(page, "/board-vision", width, height);

    await expectReadable(page.locator("body"));
  });

  test(`Start session opens the session page for the step, on ${where}`, async ({
    page,
  }) => {
    await open(page, "/board-vision", width, height);

    await page.getByRole("link", { name: "Start session" }).click();

    await expect(page).toHaveURL(/\/board-vision\/session\/fw$/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Find the square" }),
    ).toHaveCount(1);
    await expect(page).toHaveTitle(
      "Find the square, White's side | chrainer.ai",
    );
    await expect(
      page.getByText("White's side. 20 prompts, no clock."),
    ).toBeVisible();
  });
}

test("the Puzzles page keeps its address and its heading, and the phone bar keeps five tabs", async ({
  page,
}) => {
  await open(page, "/puzzles", 390, 844);

  await expect(
    page.getByRole("heading", { level: 1, name: "Practice puzzles" }),
  ).toHaveCount(1);
  await expect(page.locator(BAR).getByRole("link")).toHaveText([
    "Games",
    "Train",
    "Weak spots",
    "Bots",
  ]);
  await expect(
    page.locator(BAR).getByRole("button", { name: /^More/ }),
  ).toBeVisible();
});

test("a session address with a step that does not exist is not found", async ({
  page,
}) => {
  await open(page, "/board-vision/session/zz", 390, 844);

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Page not found",
  );
});

for (const [where, width, height] of SIZES) {
  test(`a locked step opened by its address shows a calm page with one way back, on ${where}`, async ({
    page,
  }) => {
    await open(page, "/board-vision/session/nw", width, height);

    await expect(
      page.getByRole("heading", { level: 1, name: "Name the square" }),
    ).toBeFocused();
    await expect(page).toHaveTitle("Name the square | chrainer.ai");
    await expect(
      page.getByText(
        "This step opens after step 1: Find the square, White's side.",
      ),
    ).toBeVisible();
    await expect(page.locator("[data-square]")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "End session" })).toHaveCount(
      0,
    );
    const back = page.getByRole("link", { name: "Back to Board vision" });
    const box = await back.boundingBox();
    expect(box?.height).toBeGreaterThanOrEqual(TARGET);
    await expectReadable(page.getByRole("main"));
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);

    await back.click();

    await expect(page).toHaveURL(/\/board-vision$/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Board vision" }),
    ).toBeVisible();
  });
}

test("a step opened from the hub once it is open starts a session, and a reload keeps it open because the progress is saved", async ({
  page,
}) => {
  await open(page, "/board-vision", 1280, 900, unlocking("play"));
  await page.getByRole("link", { name: "Start session" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Play the move" }),
  ).toBeFocused();
  await expect(page.getByRole("button", { name: "End session" })).toBeVisible();

  await page.reload();

  await expect(
    page.getByRole("heading", { level: 1, name: "Play the move" }),
  ).toBeVisible();
  await expect(page.getByText(/^This step opens after/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "End session" })).toBeVisible();
});

test("the practice mix and the check are locked by address until everything is mastered", async ({
  page,
}) => {
  const boardVision = await open(
    page,
    "/board-vision/session/check",
    1280,
    900,
  );
  await expect(
    page.getByRole("heading", { level: 1, name: "2-minute check" }),
  ).toBeVisible();
  await expect(
    page.getByText("This step opens after step 5: Play the move, openings."),
  ).toBeVisible();

  boardVision.store.use(unlocking("mix"));
  await page.goto("/board-vision");
  await page.getByRole("link", { name: "Practise anyway" }).click();

  await expect(
    page.getByRole("heading", { level: 1, name: "Practice" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "End session" })).toBeVisible();
});
