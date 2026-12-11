import type { Locator } from "@playwright/test";

export type Rgb = [number, number, number];
export type Spot = {
  square: string;
  fx: number;
  fy: number;
  px?: number;
  py?: number;
};

export type SpotReading = {
  pixels: Rgb[];
  tokens: Record<"mark" | "light" | "dark", Rgb>;
};

export async function readSpots(
  plate: Locator,
  spots: readonly Spot[],
): Promise<SpotReading> {
  const png = (await plate.screenshot({ animations: "disabled" })).toString(
    "base64",
  );
  return plate.evaluate(
    async (frame, [encoded, wanted]: readonly [string, readonly Spot[]]) => {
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
      const image = context.getImageData(0, 0, canvas.width, canvas.height);

      const origin = frame.getBoundingClientRect();
      const pixels = wanted.map((spot) => {
        const square = frame.querySelector(`[data-square="${spot.square}"]`);
        if (!square) throw new Error(`no square ${spot.square}`);
        const box = square.getBoundingClientRect();
        const x = Math.floor(
          box.left - origin.left + spot.fx * box.width + (spot.px ?? 0),
        );
        const y = Math.floor(
          box.top - origin.top + spot.fy * box.height + (spot.py ?? 0),
        );
        const at = (y * image.width + x) * 4;
        return [image.data[at], image.data[at + 1], image.data[at + 2]];
      });

      const resolve = (name: string) => {
        const probe = document.createElement("span");
        probe.style.color = `var(${name})`;
        document.body.append(probe);
        const css = getComputedStyle(probe).color;
        probe.remove();
        const paint = document.createElement("canvas").getContext("2d", {
          willReadFrequently: true,
        });
        if (!paint) throw new Error("no canvas to resolve colours with");
        paint.fillStyle = css;
        paint.fillRect(0, 0, 1, 1);
        const [r, g, b] = paint.getImageData(0, 0, 1, 1).data;
        return [r, g, b];
      };

      return {
        pixels,
        tokens: {
          mark: resolve("--mark-select"),
          light: resolve("--sq-light"),
          dark: resolve("--sq-dark"),
        },
      };
    },
    [png, spots] as const,
  ) as Promise<SpotReading>;
}

function luminance([r, g, b]: Rgb) {
  const [lr, lg, lb] = [r, g, b].map((channel) => {
    const value = channel / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
}

export function contrast(a: Rgb, b: Rgb) {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

export const nearly = (a: Rgb, b: Rgb, tolerance = 12) =>
  a.every((channel, i) => Math.abs(channel - b[i]) <= tolerance);
