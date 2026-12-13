import { screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { renderAt } from "@/test/helpers";

vi.mock("./Demo", () => ({
  Demo: () => {
    throw new Error("the landing page failed");
  },
}));

const WRAP = [
  "mx-auto",
  "w-[min(100%-3rem,80rem)]",
  "sm:w-[min(100%-6rem,80rem)]",
  "lg:w-[min(100%-10rem,80rem)]",
];
const GUTTER_AND_TOP_PADDING = [...WRAP, "pt-6", "sm:pt-8", "pb-16"];

test("an error page on the landing route keeps the gutter and top padding other routes have", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  await renderAt("/");

  const heading = await screen.findByRole("heading", {
    name: "Something went wrong",
  });

  const page = heading.parentElement;
  expect(page?.className.split(" ")).toEqual(
    expect.arrayContaining(GUTTER_AND_TOP_PADDING),
  );
  expect(screen.getByRole("main").className).not.toContain("w-[min(");
});

test("another route's page gets the same gutter and top padding from main", async () => {
  await renderAt("/sign-in");

  expect(screen.getByRole("main").className.split(" ")).toEqual(
    expect.arrayContaining(GUTTER_AND_TOP_PADDING),
  );
});
