import { expect, type Locator } from "@playwright/test";

const NORMAL_TEXT = 4.5;
const LARGE_TEXT = 3;

export async function expectReadable(scope: Locator) {
  await scope.evaluate(() =>
    Promise.allSettled(
      document
        .getAnimations()
        .filter(
          (animation) =>
            animation.effect?.getComputedTiming().endTime !== Infinity,
        )
        .map((animation) => animation.finished),
    ),
  );
  const failures = await scope.evaluate(
    (root, [normal, large]) => {
      type Rgba = [number, number, number, number];
      const context = document
        .createElement("canvas")
        .getContext("2d", { willReadFrequently: true });
      if (!context) throw new Error("no canvas to resolve colours with");

      const resolve = (css: string): Rgba => {
        context.clearRect(0, 0, 1, 1);
        context.fillStyle = css;
        context.fillRect(0, 0, 1, 1);
        const [r, g, b, a] = context.getImageData(0, 0, 1, 1).data;
        return [r, g, b, a / 255];
      };

      function over([r, g, b, a]: Rgba, below: Rgba): Rgba {
        const alpha = a + below[3] * (1 - a);
        const mix = (top: number, bottom: number) =>
          alpha === 0 ? 0 : (top * a + bottom * below[3] * (1 - a)) / alpha;
        return [mix(r, below[0]), mix(g, below[1]), mix(b, below[2]), alpha];
      }

      function backdrop(element: Element): Rgba {
        let colour: Rgba = [0, 0, 0, 0];
        for (
          let at: Element | null = element;
          at && colour[3] < 1;
          at = at.parentElement
        ) {
          colour = over(colour, resolve(getComputedStyle(at).backgroundColor));
        }
        return over(colour, [255, 255, 255, 1]);
      }

      function opacityOf(element: Element) {
        let opacity = 1;
        for (let at: Element | null = element; at; at = at.parentElement) {
          opacity *= Number(getComputedStyle(at).opacity);
        }
        return opacity;
      }

      function luminance([r, g, b]: Rgba) {
        const [lr, lg, lb] = [r, g, b].map((channel) => {
          const value = channel / 255;
          return value <= 0.04045
            ? value / 12.92
            : ((value + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
      }

      function ratio(a: Rgba, b: Rgba) {
        const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
        return (high + 0.05) / (low + 0.05);
      }

      const problems: string[] = [];
      for (const element of [root, ...root.querySelectorAll("*")]) {
        const text = [...element.childNodes]
          .filter((node) => node.nodeType === Node.TEXT_NODE)
          .map((node) => node.textContent?.trim() ?? "")
          .join(" ")
          .trim();
        const box = element.getBoundingClientRect();
        if (
          !text ||
          box.width <= 1 ||
          box.height <= 1 ||
          !element.checkVisibility() ||
          element.closest("[inert], :disabled, [aria-disabled='true']")
        ) {
          continue;
        }
        const style = getComputedStyle(element);
        const paint = element instanceof SVGElement ? style.fill : style.color;
        const [r, g, b, a] = resolve(paint);
        const colour = over(
          [r, g, b, a * opacityOf(element)],
          backdrop(element),
        );
        const size = parseFloat(style.fontSize);
        const bold = Number(style.fontWeight) >= 700;
        const needed = size >= 24 || (size >= 18.66 && bold) ? large : normal;
        const actual = ratio(colour, backdrop(element));
        if (actual < needed) {
          problems.push(
            `<${element.localName}> "${text.slice(0, 40)}" is ${actual.toFixed(2)}:1, needs ${needed}:1`,
          );
        }
      }
      return problems;
    },
    [NORMAL_TEXT, LARGE_TEXT] as const,
  );
  expect(failures).toEqual([]);
}
