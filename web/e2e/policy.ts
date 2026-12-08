import { expect, type Page } from "@playwright/test";

type Reporter = { reportViolation(violation: string): void };

export async function watchForViolations(
  page: Page,
  violations: string[] = [],
) {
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

export async function expectNoViolations(page: Page, violations: string[]) {
  // Chrome reports a blocked request's violation after the request has already failed
  await page.waitForTimeout(500);
  expect(violations).toEqual([]);
}
