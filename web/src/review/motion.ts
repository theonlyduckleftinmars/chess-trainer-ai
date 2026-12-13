export const loadFeatures = () =>
  import("@/lib/motionFeatures").then((module) => module.default);

export const EASE = [0.22, 0.7, 0.2, 1] as const;

export const OPEN_SECONDS = 0.32;
export const CLOSE_SECONDS = 0.24;
