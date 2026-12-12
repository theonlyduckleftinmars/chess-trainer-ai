import { expect, test } from "@playwright/test";
import {
  aBatch,
  aBlackPuzzle,
  aPuzzle,
  openPuzzles,
  showFirstPuzzle,
  solved,
} from "./puzzlesData";
import {
  band,
  LATE_SEQUENCE_MS,
  lookAt,
  MID_SEQUENCE_MS,
  nextButton,
  quietSolve,
  roomOf,
  scrollSettled,
  seen,
  tapSolve,
  watchBand,
} from "./strikeProbe";

const SIZES = [
  [320, 568],
  [375, 667],
  [375, 812],
  [390, 844],
  [412, 915],
  [1280, 720],
] as const;
const PHONES = [
  [320, 568],
  [375, 667],
] as const;
const BAND_GONE_MS = 2500;
const RESULT_DEADLINE_MS = 900;
const AFTER_NEXT_MS = 1300;
const ANSWER = "puzzle-answer";
const SUBPIXEL_PX = 1;

test.beforeEach(({ colorScheme }) => {
  test.skip(colorScheme !== "light", "the scroll checks run in light");
});

for (const [width, height] of SIZES) {
  for (const hints of [0, 2]) {
    test(`the band's centre stays inside the viewport and above the tab bar at 300 and 800 ms, with ${hints} hints and the board at the foot of the screen, at ${width} by ${height}`, async ({
      page,
    }) => {
      await watchBand(page);
      await openPuzzles(page, { width, height });
      await tapSolve(page, hints);

      for (const at of [MID_SEQUENCE_MS, LATE_SEQUENCE_MS]) {
        const look = await lookAt(page, at);
        const floor = look.barTop ?? look.viewport.height;
        expect(look.centreX).toBeGreaterThan(0);
        expect(look.centreX).toBeLessThan(look.viewport.width);
        expect(look.centreY).toBeGreaterThan(0);
        expect(look.centreY).toBeLessThan(floor);
        expect(look.fits).toBe(true);
        expect(look.covered).toBe(false);
        console.log(
          `${width}x${height}, ${hints} hints: band centre ${Math.round(look.centreX)}, ${Math.round(look.centreY)} at ${Math.round(look.at)} ms; bar top ${look.barTop === null ? "none" : Math.round(look.barTop)}`,
        );
      }
      await expect(band(page)).toContainText(
        hints > 0 ? "FOUND IT!" : "SOLVED!",
      );
    });
  }
}

for (const [width, height] of PHONES) {
  test(`after the band, focus is still on the answer heading with one focus event, and the result line and the heading are fully above the tab bar, at ${width} by ${height}`, async ({
    page,
  }) => {
    await watchBand(page);
    await openPuzzles(page, { width, height });
    await tapSolve(page);

    await expect(band(page)).toHaveCount(1);
    await expect(band(page)).toHaveCount(0, { timeout: BAND_GONE_MS });
    await scrollSettled(page);

    const { focused } = await seen(page);
    expect(focused.filter((id) => id === ANSWER)).toHaveLength(1);
    await expect(page.locator(`#${ANSWER}`)).toBeFocused();
    for (const selector of ["#puzzle-result", `#${ANSWER}`]) {
      const room = await roomOf(page, selector);
      expect(room?.top, selector).toBeGreaterThanOrEqual(0);
      expect(room?.bottom, selector).toBeLessThanOrEqual(
        (room?.floor ?? 0) + SUBPIXEL_PX,
      );
    }
  });
}

test("Tab at 300 ms leaves the focused control fully in view above the tab bar after the band, at 320 by 568", async ({
  page,
}) => {
  await watchBand(page);
  await openPuzzles(page, { width: 320, height: 568 });
  await tapSolve(page);

  await lookAt(page, MID_SEQUENCE_MS);
  await page.keyboard.press("Tab");
  await expect(nextButton(page)).toBeFocused();
  await expect(band(page)).toHaveCount(0, { timeout: BAND_GONE_MS });
  await scrollSettled(page);

  await expect(nextButton(page)).toBeFocused();
  const room = await roomOf(page, ":focus");
  expect(room?.top).toBeGreaterThanOrEqual(0);
  expect(room?.bottom).toBeLessThanOrEqual((room?.floor ?? 0) + SUBPIXEL_PX);
});

for (const [width, height] of PHONES) {
  test(`Next at 300 ms leaves no later scroll, and focus is on the new puzzle's heading, at ${width} by ${height}`, async ({
    page,
  }) => {
    await watchBand(page);
    await openPuzzles(page, {
      width,
      height,
      batches: [aBatch([aPuzzle(), aBlackPuzzle()])],
    });
    await tapSolve(page);

    await lookAt(page, MID_SEQUENCE_MS);
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");

    const heading = page.getByRole("heading", {
      level: 2,
      name: "Puzzle 2 of 2",
    });
    await expect(heading).toBeFocused();
    await expect(band(page)).toHaveCount(0);
    const before = await scrollSettled(page);
    await page.waitForTimeout(AFTER_NEXT_MS);

    expect(await page.evaluate(() => scrollY)).toBe(before);
    await expect(heading).toBeFocused();
  });
}

test("a solve the clock blocks shows its result line in view above the tab bar within 900 ms, at 320 by 568", async ({
  page,
}) => {
  await watchBand(page);
  await openPuzzles(page, {
    width: 320,
    height: 568,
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
  ).toBeFocused();

  await quietSolve(page, "e7e5");

  await expect
    .poll(
      async () => {
        const room = await roomOf(page, "#puzzle-result");
        return (
          room !== null &&
          room.top >= 0 &&
          room.bottom <= room.floor + SUBPIXEL_PX
        );
      },
      { timeout: RESULT_DEADLINE_MS },
    )
    .toBe(true);
  expect((await seen(page)).mounts).toBe(1);
});

test("report: the band's centre on the keyboard path, select and Play, at 320 by 568", async ({
  page,
}) => {
  await watchBand(page);
  await openPuzzles(page, { width: 320, height: 568 });
  await showFirstPuzzle(page);

  await quietSolve(page);
  const look = await lookAt(page, MID_SEQUENCE_MS);

  console.log(
    `keyboard path 320x568: band centre ${Math.round(look.centreX)}, ${Math.round(look.centreY)} at ${Math.round(look.at)} ms; viewport ${look.viewport.width}x${look.viewport.height}; bar top ${look.barTop === null ? "none" : Math.round(look.barTop)}`,
  );
  test.info().annotations.push({
    type: "keyboard path",
    description: `centre ${Math.round(look.centreX)}, ${Math.round(look.centreY)}; bar top ${look.barTop === null ? "none" : Math.round(look.barTop)}`,
  });
});
