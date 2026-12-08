export function securityHeaders(
  supabaseUrl: string | undefined,
  apiUrl: string | undefined,
) {
  const connectSrc = ["'self'"];
  for (const url of [supabaseUrl, apiUrl]) {
    if (url) connectSrc.push(new URL(url).origin);
  }

  return {
    "Content-Security-Policy": [
      "default-src 'self'",
      `connect-src ${connectSrc.join(" ")}`,
      "frame-ancestors 'none'",
      "object-src 'none'",
      "base-uri 'none'",
      "form-action 'self'",
    ].join("; "),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
  };
}
