export const wrap =
  "mx-auto w-[min(100%-3rem,80rem)] sm:w-[min(100%-6rem,80rem)] lg:w-[min(100%-10rem,80rem)]";

export const screen = "flex py-16 sm:min-h-svh sm:items-center sm:py-24";

export const lead = "text-lg leading-normal text-pretty lg:text-xl";

export const grid12 =
  "grid grid-cols-[minmax(0,1fr)] gap-x-3 gap-y-8 sm:gap-x-6 lg:grid-cols-12";

export const sandFrame =
  "rounded-lg bg-sand bg-[radial-gradient(70%_90%_at_12%_0%,color-mix(in_oklab,var(--sand-light)_92%,var(--paper)),transparent_70%),radial-gradient(60%_80%_at_100%_100%,color-mix(in_oklab,var(--sand-deep)_34%,var(--sand)),transparent_72%),radial-gradient(50%_60%_at_85%_10%,color-mix(in_oklab,var(--sand-light)_60%,transparent),transparent_70%)] p-5 sm:p-8 lg:p-10";

export const inverseBand =
  "bg-inverse-ground text-(color:--on-band) [--on-band:light-dark(var(--paper),var(--ink))]";

export const inverseRing = "focus-visible:outline-(--on-band)";
