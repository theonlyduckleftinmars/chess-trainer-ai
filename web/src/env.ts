import { z } from "zod";

const schema = z.object({
  VITE_SUPABASE_URL: z.url({ protocol: /^https?$/ }),
  VITE_SUPABASE_PUBLISHABLE_KEY: z.string().min(1),
  VITE_API_URL: z.url({ protocol: /^https?$/ }),
});

export const env = schema.parse(import.meta.env);
