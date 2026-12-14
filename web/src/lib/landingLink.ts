import { linkSchema, type LinkValues } from "./linkSchema";

export const LANDING_LINK_KEY = "cc-landing-link";

export function saveLandingLink(values: LinkValues): void {
  try {
    sessionStorage.setItem(LANDING_LINK_KEY, JSON.stringify(values));
  } catch {
    return;
  }
}

export function takeLandingLink(): LinkValues | null {
  try {
    const stored = sessionStorage.getItem(LANDING_LINK_KEY);
    if (stored === null) return null;
    sessionStorage.removeItem(LANDING_LINK_KEY);
    const parsed = linkSchema.safeParse(JSON.parse(stored));
    return parsed.success ? parsed.data : null;
  } catch {
    return null;
  }
}
