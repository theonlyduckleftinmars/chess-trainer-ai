import { expect, test } from "vitest";
import { securityHeaders } from "./security-headers.ts";

test("the headers the pages are served with stay exactly as ruled, so the verify pages need no new source", () => {
  expect(
    securityHeaders("https://project.supabase.co", "https://api.example.com"),
  ).toEqual({
    "Content-Security-Policy": [
      "default-src 'self'",
      "connect-src 'self' https://project.supabase.co https://api.example.com",
      "frame-ancestors 'none'",
      "object-src 'none'",
      "base-uri 'none'",
      "form-action 'self'",
    ].join("; "),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
  });
});

test("Lichess is not a source of any kind", () => {
  const policy = securityHeaders("https://a.example", "https://b.example")[
    "Content-Security-Policy"
  ];

  expect(policy).not.toContain("lichess");
});
