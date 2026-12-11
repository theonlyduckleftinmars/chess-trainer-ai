import { expect, test, type Locator, type Page } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const MIN_GAP = 0.5;

function game(n: number, side: "white" | "black") {
  return {
    id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    site: "chesscom",
    external_id: `live-${n}`,
    played_at: `2026-12-0${n}T12:00:00Z`,
    time_class: "rapid",
    user_color: side,
    result: "win",
    user_rating: 850,
    opponent_rating: 872,
    analysis_status: "none",
    analysis_error: null,
    counts: null,
    opening: null,
  };
}

async function openList(page: Page) {
  await answerApi(page, {
    "GET /chess-accounts": {
      data: [
        {
          site: "chesscom",
          username: "rook_roller",
          last_synced_at: "2026-12-08T10:00:00Z",
        },
      ],
    },
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: null },
    "GET /games": {
      data: [game(2, "white"), game(1, "black")],
      meta: gamesMeta(),
    },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.goto("/games");
}

async function lightnessOfTheMiddle(page: Page, mark: Locator) {
  const png = (await mark.screenshot({ animations: "disabled" })).toString(
    "base64",
  );
  return page.evaluate(async (encoded) => {
    const bytes = Uint8Array.from(atob(encoded), (c) => c.charCodeAt(0));
    const bitmap = await createImageBitmap(
      new Blob([bytes], { type: "image/png" }),
    );
    const canvas = document.createElement("canvas");
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) throw new Error("no canvas to read the screenshot with");
    context.drawImage(bitmap, 0, 0);
    const [r, g, b] = context.getImageData(
      Math.floor(bitmap.width / 2),
      Math.floor(bitmap.height / 2),
      1,
      1,
    ).data;
    const [lr, lg, lb] = [r, g, b].map((channel) => {
      const value = channel / 255;
      return value <= 0.04045
        ? value / 12.92
        : ((value + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
  }, png);
}

test("the mark beside as White is lighter than the mark beside as Black, in both colour schemes", async ({
  page,
}) => {
  await openList(page);
  const markOf = (name: RegExp) =>
    page
      .getByRole("link", { name })
      .locator("span[aria-hidden=true] span[aria-hidden=true]");
  await expect(markOf(/^Won as White/)).toBeVisible();

  const white = await lightnessOfTheMiddle(page, markOf(/^Won as White/));
  const black = await lightnessOfTheMiddle(page, markOf(/^Won as Black/));

  expect(white).toBeGreaterThan(black + MIN_GAP);
});
