import { expect, test } from "vitest";

const components = Object.entries(
  import.meta.glob<string>("./**/*.tsx", {
    query: "?raw",
    import: "default",
    eager: true,
  }),
).filter(([path]) => !/\.test\.tsx$/.test(path));

const writtenIn = (classes: string) =>
  components.filter(([, text]) => text.includes(classes)).map(([path]) => path);

test("the error text classes are written once, in printStyles.ts", () => {
  expect(components.length).toBeGreaterThan(30);
  expect(writtenIn("font-medium text-destructive")).toEqual([]);
});

test("the field label classes are written once, in printStyles.ts", () => {
  expect(writtenIn("leading-[1.45] font-semibold")).toEqual([]);
});
