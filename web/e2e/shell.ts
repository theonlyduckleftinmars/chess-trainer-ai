import type { Page } from "@playwright/test";

export const BAR = "nav[data-tab-bar]";
const LG = 1024;
const BAND_CONTROLS = 8;
const TAB_CONTROLS = 5;

export const shownControls = (width: number) =>
  width >= LG ? BAND_CONTROLS : 2 + TAB_CONTROLS;

export const targetsOf = (page: Page, kinds: string) =>
  page.locator(`header, main, ${BAR}`).locator(kinds).filter({ visible: true });

export const shellFits = (page: Page) =>
  page.evaluate((selector) => {
    const controls = document.querySelectorAll(
      `header a, header button, ${selector} > a, ${selector} > div > button`,
    );
    return [...controls]
      .filter((control) => control.getClientRects().length > 0)
      .map((control) => {
        const box = control.getBoundingClientRect();
        return box.left >= 0 && box.right <= window.innerWidth;
      });
  }, BAR);
