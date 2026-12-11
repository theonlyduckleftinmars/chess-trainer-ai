import { expect, type Page } from "@playwright/test";

const MAX_LAYOUT_SHIFT = 0.1;
const SETTLE_MS = 200;

type Shift = PerformanceEntry & {
  value: number;
  hadRecentInput: boolean;
  sources?: { node: Node | null }[];
};

function layoutShift(page: Page, since: number) {
  return page.evaluate(
    ([after, settle]) =>
      new Promise<{ total: number; steps: string[] }>((resolve) => {
        let total = 0;
        const steps: string[] = [];
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            const shift = entry as Shift;
            if (shift.hadRecentInput || shift.startTime <= after) continue;
            total += shift.value;
            const moved = (shift.sources ?? [])
              .map((source) => source.node?.nodeName ?? "?")
              .join(" ");
            steps.push(
              `${shift.value.toFixed(3)} at ${Math.round(shift.startTime)} ms moved ${moved}`,
            );
          }
        }).observe({ type: "layout-shift", buffered: true });
        setTimeout(() => resolve({ total, steps }), settle);
      }),
    [since, SETTLE_MS],
  );
}

export async function expectLittleShift(page: Page, since = 0) {
  const { total, steps } = await layoutShift(page, since);
  expect(total, steps.join("; ")).toBeLessThanOrEqual(MAX_LAYOUT_SHIFT);
}
