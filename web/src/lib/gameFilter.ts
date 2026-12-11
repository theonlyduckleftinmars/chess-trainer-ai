import { z } from "zod";
import { colors, sites, timeClasses } from "./vocab";

const MAX_OPENING_LENGTH = 120;
const MAX_PAGE = 500;

export const gameFilterSchema = z.object({
  opening: z
    .string()
    .min(1)
    .max(MAX_OPENING_LENGTH)
    .regex(/^[^\p{Cc}]+$/u)
    .optional()
    .catch(undefined),
  color: z.enum(colors).optional().catch(undefined),
  site: z.enum(sites).optional().catch(undefined),
  time_class: z.enum(timeClasses).optional().catch(undefined),
});

export const gamesSearchSchema = gameFilterSchema.extend({
  page: z.number().int().min(1).max(MAX_PAGE).optional().catch(undefined),
});

export const repertoireFilterSchema = gameFilterSchema.pick({
  site: true,
  time_class: true,
});

export type GameFilter = z.infer<typeof gameFilterSchema>;
export type RepertoireFilter = z.infer<typeof repertoireFilterSchema>;

export function withParams(
  path: string,
  params: Record<string, string | null | undefined>,
) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value);
  }
  const text = query.toString();
  return text ? `${path}?${text}` : path;
}
