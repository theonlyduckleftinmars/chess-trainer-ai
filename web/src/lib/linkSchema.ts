import { z } from "zod";
import { sites } from "./vocab";

export const linkSchema = z.object({
  site: z.enum(sites),
  username: z
    .string()
    .trim()
    .regex(
      /^[A-Za-z0-9_-]{2,30}$/,
      "Use 2 to 30 letters, numbers, hyphens or underscores.",
    ),
});

export type LinkValues = z.infer<typeof linkSchema>;
