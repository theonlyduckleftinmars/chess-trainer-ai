import { cn, textLink } from "@/lib/utils";

export const notice =
  "flex w-fit max-w-full flex-wrap items-center gap-x-4 gap-y-2 rounded-[3px] border border-border px-4 py-3";

export const link = cn(
  textLink,
  "font-semibold text-spot decoration-spot/45 hover:decoration-current focus-visible:outline-2 focus-visible:outline-offset-2",
);

export const targetLink = cn(link, "inline-flex min-h-11 items-center");
