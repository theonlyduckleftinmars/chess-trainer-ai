import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const focusRing =
  "focus-visible:outline-2 focus-visible:outline-offset-2";

export const textLink = `font-medium text-cobalt underline decoration-cobalt/45 underline-offset-4 hover:decoration-current ${focusRing}`;

export const frame = (wide: boolean) =>
  cn("mx-auto px-6", wide ? "max-w-5xl" : "max-w-2xl");
