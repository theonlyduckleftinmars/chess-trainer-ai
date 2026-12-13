import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: [
        "display",
        "headline",
        "title",
        "card-title",
        "body",
        "small",
        "label",
        "statement",
      ],
      radius: ["board", "tile", "btn"],
    },
  },
});

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const focusRing =
  "focus-visible:outline-2 focus-visible:outline-offset-2";

export const textLink = `font-medium text-cobalt underline decoration-cobalt/45 underline-offset-4 hover:decoration-current ${focusRing}`;

export const frame = (wide: boolean) =>
  cn("mx-auto px-6", wide ? "max-w-5xl" : "max-w-2xl");

export const wideFrame =
  "mx-auto w-[min(100%-3rem,80rem)] sm:w-[min(100%-6rem,80rem)] lg:w-[min(100%-10rem,80rem)]";
