export function securityHeaders(supabaseUrl: string | undefined) {
  const connectSrc = ["'self'"];
  if (supabaseUrl) connectSrc.push(new URL(supabaseUrl).origin);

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
