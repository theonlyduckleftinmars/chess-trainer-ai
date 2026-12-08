import { expect, test, type Page } from "@playwright/test";

const expectedHeaders = {
  "content-security-policy": [
    "default-src 'self'",
    "connect-src 'self' http://localhost:54399",
    "frame-ancestors 'none'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
  ].join("; "),
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
};

type Reporter = { reportViolation(violation: string): void };

async function watchForViolations(page: Page) {
  const violations: string[] = [];
  await page.exposeFunction("reportViolation", (violation: string) =>
    violations.push(violation),
  );
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (event) => {
      (window as unknown as Reporter).reportViolation(
        `${event.violatedDirective}: ${event.blockedURI}`,
      );
    });
  });
  return violations;
}

async function expectNoViolations(page: Page, violations: string[]) {
  // Chrome reports a blocked request's violation after the request has already failed
  await page.waitForTimeout(500);
  expect(violations).toEqual([]);
}

async function visit(page: Page, path: string, heading: string) {
  const response = await page.goto(path);
  expect(response?.headers()).toMatchObject(expectedHeaders);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
}

test("every page loads under the content security policy when signed out", async ({
  page,
}) => {
  const violations = await watchForViolations(page);

  await visit(page, "/", "Review your games against your own goal");
  await visit(page, "/sign-up", "Create your account");
  await visit(page, "/sign-in", "Sign in");
  await visit(page, "/forgot-password", "Forgot your password?");
  await visit(page, "/nowhere", "Page not found");
  await visit(page, "/games", "Sign in");
  expect(new URL(page.url()).searchParams.get("redirect")).toBe("/games");

  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Enter your password.")).toBeVisible();
  await page.getByLabel("Email").fill("someone@example.com");
  await page.getByLabel("Password").fill("a long enough password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("Something went wrong");

  await expectNoViolations(page, violations);
});

test("every page loads under the content security policy when signed in", async ({
  page,
}) => {
  const violations = await watchForViolations(page);
  const session = {
    access_token: "access",
    refresh_token: "refresh",
    token_type: "bearer",
    expires_in: 3600,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    user: {
      id: "00000000-0000-4000-8000-000000000001",
      aud: "authenticated",
      app_metadata: {},
      user_metadata: {},
      created_at: "2026-12-08T00:00:00Z",
    },
  };
  await page.addInitScript(
    (stored) =>
      localStorage.setItem("supabase.auth.token", JSON.stringify(stored)),
    session,
  );

  await visit(page, "/games", "Your games");
  await visit(page, "/", "Your games");
  await visit(page, "/sign-in", "Your games");
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();

  await expectNoViolations(page, violations);
});
