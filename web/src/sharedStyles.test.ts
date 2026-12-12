import { expect, test } from "vitest";
import {
  errorText,
  fieldLabel,
  linkRow,
  notice,
  rowLink,
  sectionHead,
  sectionTitle,
} from "@/components/printStyles";
import { severityShape } from "@/components/SeverityMark";
import { textLink } from "@/lib/utils";
import { severityMark, severityName } from "@/review/labels";
import { iconButton, insetRing, panel } from "@/review/styles";

const sources = Object.entries(
  import.meta.glob<string>("./**/*.{ts,tsx}", {
    query: "?raw",
    import: "default",
    eager: true,
  }),
).filter(([path]) => !/\.test\.tsx?$|^\.\/test\//.test(path));

const components = sources.filter(([path]) => path.endsWith(".tsx"));

const writtenIn = (classes: string) =>
  components.filter(([, text]) => text.includes(classes)).map(([path]) => path);

const SHARED = {
  notice,
  sectionHead,
  sectionTitle,
  linkRow,
  rowLink,
  errorText,
  fieldLabel,
  textLink,
  panel,
  insetRing,
};
const SHARED_TARGETS = { linkRow, rowLink, iconButton };
const SEVERITIES = ["inaccuracy", "mistake", "blunder"] as const;
const OLD_TOKEN =
  /\b(?:bg|text|border|ring|decoration|outline|fill|stroke)-(?:background|foreground|muted-foreground|destructive|spot|primary|secondary|accent|input)\b|var\(--(?:background|foreground|muted-foreground|destructive|spot|primary|secondary|accent|input|ring)\)/;

test("the error text classes are written once, in printStyles.ts", () => {
  expect(components.length).toBeGreaterThan(30);
  expect(writtenIn("font-medium text-error-ink")).toEqual([]);
  expect(errorText).toContain("text-error-ink");
});

test("the field label classes are written once, in printStyles.ts", () => {
  expect(writtenIn("leading-[1.45] font-medium")).toEqual([]);
  expect(fieldLabel).toBe("leading-[1.45] font-medium");
});

test("the shared style helpers are written in the DESIGN.md token names", () => {
  for (const [name, classes] of Object.entries(SHARED)) {
    expect({ name, old: OLD_TOKEN.test(classes) }).toEqual({
      name,
      old: false,
    });
  }
  expect(textLink).toContain("text-cobalt");
  expect(sectionHead).toContain("border-line-strong");
  expect(sectionTitle).toContain("text-card-title");
  expect(panel).toContain("border-ink");
});

test("the shared targets are 44 px", () => {
  for (const [name, classes] of Object.entries(SHARED_TARGETS)) {
    expect({
      name,
      tall: /\b(?:min-h-11|size-11|h-11)\b/.test(classes),
    }).toEqual({ name, tall: true });
  }
});

test("no area keeps its own notice, link or button styles", () => {
  const areaStyles = sources.filter(([path]) =>
    /^\.\/(?!components\/)[a-z]+\/styles\.ts$/.test(path),
  );
  const shared =
    /export const (?:notice|link|textLink|rowLink|targetLink|quietButton|phoneTarget)\b/;

  expect(
    areaStyles.filter(([, text]) => shared.test(text)).map(([path]) => path),
  ).toEqual([]);
  expect(sources.map(([path]) => path)).not.toContain("./games/Failure.tsx");
});

test("the radii come from the rounded-sm, rounded-md and rounded-lg tokens, never a literal", () => {
  expect(writtenIn("rounded-[3px]")).toEqual([]);
  expect(
    components
      .filter(([, text]) => /rounded-\[(?:4|6|8|12|20)px\]/.test(text))
      .map(([path]) => path),
  ).toEqual([]);
});

test("a select takes its look from SelectField, so it has one arrow", () => {
  const overriding = components.filter(([, text]) =>
    /<SelectField[^>]*className=/.test(text),
  );

  expect(overriding.map(([path]) => path)).toEqual([]);
});

test("a failure notice is not wrapped in another notice", () => {
  const wrapped = components.filter(([, text]) =>
    /className=\{[^}]*\bnotice\b[^}]*\}>\s*<FailureNotice/.test(text),
  );

  expect(wrapped.map(([path]) => path)).toEqual([]);
});

test("no component boxes its children in a notice, which would nest a failure notice in a second box", () => {
  const boxing = components.filter(([, text]) =>
    /className=\{cn\(\s*notice\b[^)]*\)\}\s*>\s*\{children\}/.test(text),
  );

  expect(boxing.map(([path]) => path)).toEqual([]);
});

const SUMMARY =
  "flex min-h-11 cursor-pointer items-center gap-2 rounded-sm font-medium text-ink";

test("the disclosure summary classes are written once, in Disclosure.tsx", () => {
  expect(writtenIn("min-h-11 cursor-pointer items-center")).toEqual([
    "./components/Disclosure.tsx",
  ]);
  expect(writtenIn(SUMMARY)).toEqual(["./components/Disclosure.tsx"]);
});

test("the disclosure summary is a native summary at least 44 px tall that is never animated", () => {
  const source = Object.fromEntries(components)["./components/Disclosure.tsx"];

  expect(source).toContain("<details");
  expect(source).toContain("<summary");
  expect(source).not.toMatch(/\b(?:transition|animate|duration|motion)\b/);
  expect(SUMMARY).toContain("min-h-11");
});

test("a notice is one hairline box, with no shadow", () => {
  expect(notice).toMatch(/\bborder\b/);
  expect(notice).not.toMatch(/shadow/);
});

test("each severity has its own shape, its own mark and its own word, so colour is never the only signal", () => {
  const shapeOf = SEVERITIES.map((severity) => severityShape[severity]);
  const markOf = SEVERITIES.map((severity) => severityMark[severity]);
  const wordOf = SEVERITIES.map((severity) => severityName(severity));

  expect(new Set(shapeOf).size).toBe(3);
  expect(markOf).toEqual(["?!", "?", "??"]);
  expect(wordOf).toEqual(["Inaccuracy", "Mistake", "Blunder"]);
});
