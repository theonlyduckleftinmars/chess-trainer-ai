import { expect, test } from "vitest";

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

test("the error text classes are written once, in printStyles.ts", () => {
  expect(components.length).toBeGreaterThan(30);
  expect(writtenIn("font-medium text-destructive")).toEqual([]);
});

test("the field label classes are written once, in printStyles.ts", () => {
  expect(writtenIn("leading-[1.45] font-semibold")).toEqual([]);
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

test("the 3 px radius is the rounded-md token, never a literal", () => {
  expect(writtenIn("rounded-[3px]")).toEqual([]);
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

test("the disclosure summary classes are written once, in Disclosure.tsx", () => {
  expect(writtenIn("min-h-11 cursor-pointer items-center")).toEqual([
    "./components/Disclosure.tsx",
  ]);
});
