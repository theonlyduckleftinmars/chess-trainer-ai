import type { Locator } from "@playwright/test";

export const COUNTS =
  /\d+ (inaccuracy|inaccuracies|mistake|mistakes|blunder|blunders)/;

export async function countsOf(row: Locator) {
  return (await row.locator("p", { hasText: COUNTS }).textContent()) ?? "";
}

export async function titleOf(row: Locator) {
  const snapshot = await row.getByRole("link").ariaSnapshot();
  const name = /^- link "([^"]+)"/.exec(snapshot)?.[1];
  if (!name) throw new Error(`the row's link has no name: ${snapshot}`);
  return name;
}
