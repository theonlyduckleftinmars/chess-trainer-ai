import { z } from "zod";

const MAX_PASSWORD_BYTES = 72;
const utf8 = new TextEncoder();

export const passwordRule = z
  .string()
  .min(12, "Use at least 12 characters.")
  .refine(
    (value) => utf8.encode(value).length <= MAX_PASSWORD_BYTES,
    `Use at most ${MAX_PASSWORD_BYTES} characters. Accented letters and emoji count as more than one.`,
  );
