import { expect, type Page } from "@playwright/test";
import {
  dayNumber,
  itemsOf,
  newProgress,
  STEP_IDS,
  type Progress,
  type SessionId,
} from "../src/boardVision/mastery";

const PROGRESS_KEY = ["board-vision", "progress"];
const START_LINKS: Record<SessionId, string> = {
  fw: "Start session",
  nw: "Start session",
  fb: "Start session",
  nb: "Start session",
  play: "Start session",
  check: "Start the check",
  mix: "Practise anyway",
};
const SESSION_PATH = "/board-vision/session/";

export function unlocking(id: SessionId): Progress {
  const today = dayNumber(new Date());
  const fresh = newProgress(today);
  const at = STEP_IDS.findIndex((stepId) => stepId === id);
  const mastered = at < 0 ? STEP_IDS : STEP_IDS.slice(0, at);
  const steps = { ...fresh.steps };
  for (const stepId of mastered) {
    steps[stepId] = Object.fromEntries(
      itemsOf(stepId).map((key) => [
        key,
        { state: "mastered" as const, run: 3, days: [1, 2], due: today + 14 },
      ]),
    );
  }
  return { steps, checkAt: id === "check" ? today : fresh.checkAt };
}

export async function seedProgress(page: Page, progress: Progress) {
  await page.evaluate(
    ([key, value]) => {
      type Client = { setQueryData: (key: unknown, value: unknown) => void };
      type Fiber = {
        child: Fiber | null;
        sibling: Fiber | null;
        memoizedProps: { client?: Client } | null;
      };
      const root = document.getElementById("root") as unknown as Record<
        string,
        Fiber | undefined
      >;
      const container = Object.keys(root).find((name) =>
        name.startsWith("__reactContainer$"),
      );
      const stack = container && root[container] ? [root[container]] : [];
      while (stack.length > 0) {
        const fiber = stack.pop()!;
        const client = fiber.memoizedProps?.client;
        if (client && typeof client.setQueryData === "function") {
          client.setQueryData(key, value);
          return;
        }
        if (fiber.sibling) stack.push(fiber.sibling);
        if (fiber.child) stack.push(fiber.child);
      }
      throw new Error("no query client in the page");
    },
    [PROGRESS_KEY, progress] as const,
  );
}

export async function goToSession(page: Page, path: string) {
  const id = path.slice(SESSION_PATH.length) as SessionId;
  if (!path.startsWith(SESSION_PATH) || id === "fw") {
    await page.goto(path);
    return;
  }
  const hub = page.getByRole("heading", { level: 1, name: "Board vision" });
  await page.goto("/board-vision");
  await expect(hub).toBeVisible();
  await seedProgress(page, unlocking(id));
  await page.getByRole("link", { name: START_LINKS[id] }).click();
  await expect(hub).toBeHidden();
}
