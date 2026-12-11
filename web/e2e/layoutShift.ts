import { expect, type Locator, type Page } from "@playwright/test";

const MAX_LAYOUT_SHIFT = 0.1;
const SETTLE_MS = 200;
const MOVE_TOLERANCE_PX = 0.5;

type Shift = PerformanceEntry & {
  value: number;
  hadRecentInput: boolean;
  sources?: { node: Node | null }[];
};

export function layoutShift(page: Page, since: number) {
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

export async function holdAbove(edge: Locator) {
  return edge.evaluateHandle((node, tolerance) => {
    const place = (element: Element) => {
      const box = element.getBoundingClientRect();
      return [box.left + scrollX, box.top + scrollY];
    };
    const limit = place(node)[1] + tolerance;
    const held = new Map<Element, number[]>();
    for (const element of document.querySelectorAll("*")) {
      const at = place(element);
      if (at[1] <= limit) held.set(element, at);
    }
    return held;
  }, MOVE_TOLERANCE_PX);
}

export async function expectNoneMoved(
  held: Awaited<ReturnType<typeof holdAbove>>,
) {
  const { checked, moved } = await held.evaluate((positions, tolerance) => {
    const moved: string[] = [];
    let checked = 0;
    for (const [element, [left, top]] of positions) {
      if (!element.isConnected) continue;
      checked += 1;
      const box = element.getBoundingClientRect();
      const dx = box.left + scrollX - left;
      const dy = box.top + scrollY - top;
      if (Math.abs(dx) > tolerance || Math.abs(dy) > tolerance) {
        moved.push(`${element.tagName.toLowerCase()} moved by ${dx}, ${dy}`);
      }
    }
    return { checked, moved };
  }, MOVE_TOLERANCE_PX);
  expect(checked).toBeGreaterThan(0);
  expect(moved).toEqual([]);
}
