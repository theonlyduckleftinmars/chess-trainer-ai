import type { Page } from "@playwright/test";

export const SESSION_KEY = "supabase.auth.token";
export const MOVE_LIST_KEY = "puzzle-move-list";

export async function padBeforeSessionWrites(page: Page) {
  await page.addInitScript((key) => {
    const { setItem, removeItem } = Storage.prototype;
    function pad(storage: Storage) {
      for (let i = 0; i < 2; i++) {
        setItem.call(
          storage,
          `padding-${i}`,
          "x".repeat(200_000) + crypto.randomUUID(),
        );
      }
    }
    Storage.prototype.setItem = function (this: Storage, name, value) {
      if (name === key) pad(this);
      setItem.call(this, name, value);
    };
    Storage.prototype.removeItem = function (this: Storage, name) {
      if (name === key) pad(this);
      removeItem.call(this, name);
    };
  }, SESSION_KEY);
}
