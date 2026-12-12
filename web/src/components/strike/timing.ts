export const STRIKE_MS = {
  snap: 90,
  in: 220,
  hold: 520,
  out: 160,
  word: 140,
  bolt: 200,
  boltCut: 120,
  plateLag: 16,
  fade: 120,
  gap: 1000,
} as const;

export const BAND_OUT_AT_MS =
  STRIKE_MS.bolt + STRIKE_MS.boltCut + STRIKE_MS.hold;
export const BAND_TOTAL_MS = BAND_OUT_AT_MS + STRIKE_MS.out;

export const EASE_IN = [0.16, 1, 0.3, 1] as const;
export const EASE_OUT = [0.7, 0, 0.84, 0] as const;

export const seconds = (ms: number) => ms / 1000;
