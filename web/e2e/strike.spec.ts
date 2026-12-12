import { expect, test } from "@playwright/test";
import { expectNoViolations, watchForViolations } from "./policy";
import {
  band,
  lookAt,
  MID_SEQUENCE_MS,
  nextButton,
  quietSolve,
  seen,
  SEQUENCE_MS,
  sticker,
  watchBand,
} from "./strikeProbe";
import {
  aBatch,
  aBlackPuzzle,
  aPuzzle,
  openPuzzles,
  showFirstPuzzle,
  solved,
} from "./puzzlesData";

const SIZES = [
  [320, 568],
  [375, 667],
  [1280, 720],
] as const;
const MIN_WORD_CONTRAST = 4.5;
const MIN_PLATE_CONTRAST = 3;
const MIN_EDGE_CONTRAST = 2;
const SWAP_SETTLED_MS = 100;

for (const [width, height] of SIZES) {
  test(`the whole sequence runs with no policy violation, no layout shift from the band or sticker or after the panel arrives, and an unchanged status line, and leaves the flat sticker, at ${width} by ${height}`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    await watchBand(page);
    await openPuzzles(page, { width, height });
    await showFirstPuzzle(page);

    await quietSolve(page);
    const look = await lookAt(page, MID_SEQUENCE_MS);
    await expect(band(page)).toHaveCount(0, { timeout: SEQUENCE_MS * 2 });

    expect(look.word).toBeGreaterThanOrEqual(MIN_WORD_CONTRAST);
    expect(look.plate).toBeGreaterThanOrEqual(MIN_PLATE_CONTRAST);
    expect(look.edge).toBeGreaterThanOrEqual(MIN_EDGE_CONTRAST);
    expect(look.plateShown).toBe(true);
    expect(look.fits).toBe(true);
    test.info().annotations.push({
      type: "contrast",
      description: `word on panel ${look.word.toFixed(2)}:1; plate on panel ${look.plate.toFixed(2)}:1; panel edge on band ${look.edge.toFixed(2)}:1 (decorative)`,
    });
    expect((await seen(page)).mounts).toBe(1);
    await expect(sticker(page)).toHaveText("SOLVED");
    await expect(sticker(page)).toHaveCSS("opacity", "1");
    await expect(
      page.getByRole("status").filter({ hasText: "Solved." }),
    ).toHaveText(/^\s*Solved\. Your winning chance stays at 62%\.\s*$/);
    await expect(
      page.getByRole("heading", { level: 3, name: "The answer" }),
    ).toBeFocused();
    await expectNoViolations(page, violations);
    const { firstAt, shifts } = await seen(page);
    expect(shifts.filter((shift) => shift.inStrike)).toEqual([]);
    expect(
      shifts.filter((shift) => shift.at > (firstAt ?? 0) + SWAP_SETTLED_MS),
    ).toEqual([]);
  });

  test(`Next works about 300 ms in and ends the band at once, at ${width} by ${height}`, async ({
    page,
  }) => {
    const violations = await watchForViolations(page);
    await watchBand(page);
    await openPuzzles(page, {
      width,
      height,
      batches: [aBatch([aPuzzle(), aBlackPuzzle()])],
    });
    await showFirstPuzzle(page);

    await quietSolve(page);
    const look = await lookAt(page, MID_SEQUENCE_MS);
    expect(look.covered).toBe(false);
    await page.keyboard.press("Tab");
    await expect(nextButton(page)).toBeFocused();
    await page.keyboard.press("Enter");

    await expect(
      page.getByRole("heading", { level: 2, name: "Puzzle 2 of 2" }),
    ).toBeFocused();
    await expect(band(page)).toHaveCount(0);
    await expect(sticker(page)).toHaveCount(0);
    await expectNoViolations(page, violations);
  });
}

test("a second solve inside a second shows the sticker and no band", async ({
  page,
}) => {
  await watchBand(page);
  await openPuzzles(page, {
    batches: [aBatch([aPuzzle(), aBlackPuzzle()])],
    attempt: { data: solved },
  });
  await showFirstPuzzle(page);

  await quietSolve(page);
  await lookAt(page, MID_SEQUENCE_MS / 2);
  await nextButton(page).evaluate((node) =>
    (node as HTMLButtonElement).click(),
  );
  await expect(
    page.getByRole("heading", { level: 2, name: "Puzzle 2 of 2" }),
  ).toBeVisible();
  await quietSolve(page, "e7e5");

  await expect(sticker(page)).toHaveText("SOLVED");
  await page.waitForTimeout(SEQUENCE_MS);
  expect((await seen(page)).mounts).toBe(1);
  await expect(band(page)).toHaveCount(0);
});

test("a solve after the hints says FOUND IT", async ({ page }) => {
  await watchBand(page);
  await openPuzzles(page);
  await showFirstPuzzle(page);
  await page.getByRole("button", { name: "Hint: what went wrong" }).click();

  await quietSolve(page);

  await expect(band(page)).toContainText("FOUND IT!");
  await expect(sticker(page)).toHaveText("FOUND IT");
});

for (const [width, height] of SIZES) {
  test(`under reduced motion the band never mounts and the sticker only fades in, at ${width} by ${height}`, async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const violations = await watchForViolations(page);
    await watchBand(page);
    await openPuzzles(page, { width, height });
    await showFirstPuzzle(page);

    await quietSolve(page);

    await expect(sticker(page)).toHaveText("SOLVED");
    await expect(sticker(page)).toHaveCSS("opacity", "1");
    await page.waitForTimeout(SEQUENCE_MS + 300);
    expect((await seen(page)).mounts).toBe(0);
    await expect(band(page)).toHaveCount(0);
    await expectNoViolations(page, violations);
  });
}
