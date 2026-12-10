import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const textLink = "underline underline-offset-4";

export const frame = (wide: boolean) =>
  cn("mx-auto px-6", wide ? "max-w-5xl" : "max-w-2xl");
