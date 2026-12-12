import { expect, test, type Page } from "@playwright/test";
import { build } from "vite";
import { expectNoViolations, watchForViolations } from "./policy";

let bundled: Promise<string> | undefined;

function bundleProbe() {
  bundled ??= build({
    configFile: false,
    logLevel: "silent",
    define: { "process.env.NODE_ENV": '"production"' },
    build: {
      write: false,
      lib: {
        entry: "e2e/motionProbe.ts",
        formats: ["iife"],
        name: "motionProbe",
      },
    },
  }).then((result) => {
    const [first] = [result]
      .flat()
      .flatMap((bundle) => ("output" in bundle ? bundle.output : []));
    if (first?.type !== "chunk") throw new Error("The probe did not bundle.");
    return first.code;
  });
  return bundled;
}

async function runProbe(page: Page) {
  const violations = await watchForViolations(page);
  const body = await bundleProbe();
  await page.route("**/motion-probe.js", (route) =>
    route.fulfill({ contentType: "text/javascript", body }),
  );
  const response = await page.goto("/");
  expect(response?.headers()["content-security-policy"]).not.toContain(
    "unsafe-inline",
  );
  await page.evaluate(
    () =>
      new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "/motion-probe.js";
        script.onload = resolve;
        script.onerror = () => reject(new Error("The probe was blocked."));
        document.head.append(script);
      }),
  );
  await expect(page.locator("#full")).toHaveCSS("opacity", "1");
  await expect(page.locator("#lazy")).toHaveCSS("opacity", "1");
  await expectNoViolations(page, violations);
}

const slide = (page: Page) =>
  page
    .locator("#full")
    .evaluate((el) => new DOMMatrix(getComputedStyle(el).transform).m41);

test("Motion animates under the content security policy with no violation", async ({
  page,
}) => {
  await runProbe(page);

  expect(await slide(page)).toBeLessThan(200);
});

test("an animation that moves skips straight to its end when the visitor asks for reduced motion", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await runProbe(page);

  expect(await slide(page)).toBe(200);
});
