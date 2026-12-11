import { expect, test, type Locator, type Page } from "@playwright/test";
import { answerApi, gamesMeta } from "./fakeApi";
import { answerAuth, seed, signInAs } from "./signedIn";

const NOW = new Date("2026-12-10T10:00:30Z");
const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;
const FIRST_WIDTH = 320;
const LAST_WIDTH = 430;
const HEIGHT = 800;
const SAME_SPOT_PX = 0.5;
const TEXT_SCALES = [1.05, 0.95];

const sites = [
  ["chesscom", "chess.com"],
  ["lichess", "Lichess"],
] as const;
const wordings = [
  ["just now", 20_000],
  ["59 min ago", 59 * MINUTE_MS + 20_000],
  ["23 hours ago", 23 * HOUR_MS + 20_000],
  ["2 days ago", 2 * DAY_MS + 20_000],
  ["not imported yet", null],
] as const;
const widths = Array.from(
  { length: LAST_WIDTH - FIRST_WIDTH + 1 },
  (_, n) => FIRST_WIDTH + n,
);

type Box = { x: number; y: number; width: number; height: number };

async function openGames(
  page: Page,
  site: string,
  name: string,
  age: number | null,
  fonts: "blocked" | "loaded",
) {
  await page.clock.setFixedTime(NOW);
  if (fonts === "blocked") await page.route("**/*.woff2", (r) => r.abort());
  await answerApi(page, {
    "GET /chess-accounts": {
      data: [
        {
          site,
          username: "rook_roller",
          verified_at: "2026-12-11T10:00:00Z",
          last_synced_at:
            age === null ? null : new Date(NOW.getTime() - age).toISOString(),
        },
      ],
    },
    "GET /goals": { data: [] },
    "GET /syncs/latest": { data: null },
    "GET /games": { data: [], meta: gamesMeta() },
  });
  await answerAuth(page, signInAs("a"));
  await seed(page, "a");
  await page.setViewportSize({ width: FIRST_WIDTH, height: HEIGHT });
  await page.goto("/games");
  const button = page.getByRole("button", { name: `Sync ${name}` });
  await expect(button).toBeVisible();
  await page.waitForFunction(
    (wanted) =>
      [...document.fonts].some(
        (face) => /^"?Archivo"?$/.test(face.family) && face.status === wanted,
      ),
    fonts === "blocked" ? "error" : "loaded",
  );
  return button;
}

function drift(spots: Box[], width: number) {
  const [first, ...rest] = spots;
  return rest.flatMap((spot) =>
    (["x", "y", "width", "height"] as const)
      .filter((key) => Math.abs(spot[key] - first[key]) > SAME_SPOT_PX)
      .map((key) => `${width} px: ${key} ${first[key]} vs ${spot[key]}`),
  );
}

async function boxOf(target: Locator) {
  const box = await target.boundingBox();
  if (!box) throw new Error("nothing to measure");
  return box;
}

for (const [site, name] of sites) {
  for (const [wording, age] of wordings) {
    const label = `${name} with "${wording}"`;

    test(`the Sync button of ${label} holds its place with the fallback font and with Archivo, at every width from ${FIRST_WIDTH} to ${LAST_WIDTH} pixels`, async ({
      page,
      context,
    }) => {
      const archivoPage = await context.newPage();
      const [fallback, archivo] = await Promise.all([
        openGames(page, site, name, age, "blocked"),
        openGames(archivoPage, site, name, age, "loaded"),
      ]);

      const drifts: string[] = [];
      for (const width of widths) {
        await Promise.all(
          [page, archivoPage].map((p) =>
            p.setViewportSize({ width, height: HEIGHT }),
          ),
        );
        const spots = await Promise.all([boxOf(fallback), boxOf(archivo)]);
        drifts.push(...drift(spots, width));
        expect(spots[1].height).toBeGreaterThanOrEqual(44);
      }
      expect(drifts).toEqual([]);
    });

    test(`the Sync button of ${label} holds its place when the text is a few percent wider or narrower, at every width from ${FIRST_WIDTH} to ${LAST_WIDTH} pixels`, async ({
      page,
    }) => {
      const button = await openGames(page, site, name, age, "loaded");

      const drifts: string[] = [];
      for (const width of widths) {
        await page.setViewportSize({ width, height: HEIGHT });
        const spots = await button.evaluate((el, scales) => {
          const text = el.parentElement?.querySelector("p");
          if (!text) throw new Error("no account text");
          return [1, ...scales].map((scale) => {
            text.style.fontSize = `${scale}em`;
            const { x, y, width, height } = el.getBoundingClientRect();
            return { x, y, width, height };
          });
        }, TEXT_SCALES);
        drifts.push(...drift(spots, width));
      }
      expect(drifts).toEqual([]);
    });
  }
}

test(`the top bar is as tall with the fallback font as with Archivo, at every width from ${FIRST_WIDTH} to ${LAST_WIDTH} pixels`, async ({
  page,
  context,
}) => {
  const archivoPage = await context.newPage();
  await Promise.all([
    openGames(page, "chesscom", "chess.com", null, "blocked"),
    openGames(archivoPage, "chesscom", "chess.com", null, "loaded"),
  ]);
  const bars = [page, archivoPage].map((p) => p.getByRole("banner"));

  const drifts: string[] = [];
  for (const width of widths) {
    await Promise.all(
      [page, archivoPage].map((p) =>
        p.setViewportSize({ width, height: HEIGHT }),
      ),
    );
    drifts.push(...drift(await Promise.all(bars.map(boxOf)), width));
  }
  expect(drifts).toEqual([]);
});
