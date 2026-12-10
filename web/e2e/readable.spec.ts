import { expect, test } from "@playwright/test";
import { expectReadable } from "./readable";

const FADE_MS = 600;

test("the readability check waits for a colour fade to end before it reads", async ({
  page,
}) => {
  await page.goto("/sign-in");
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toBeVisible();

  await heading.evaluate((element, ms) => {
    const style = (element as HTMLElement).style;
    style.color = "var(--background)";
    element.getBoundingClientRect();
    style.transition = `color ${ms}ms linear`;
    style.color = "var(--foreground)";
    element.getBoundingClientRect();
  }, FADE_MS);
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(1);

  await expectReadable(page.locator("body"));
});

test("the readability check does not wait for an animation that never ends", async ({
  page,
}) => {
  await page.goto("/sign-in");
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toBeVisible();

  await heading.evaluate((element) =>
    element.animate([{ opacity: 1 }, { opacity: 1 }], {
      duration: 1000,
      iterations: Infinity,
    }),
  );

  await expectReadable(page.locator("body"));
});
