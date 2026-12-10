import { screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { renderAt } from "@/test/helpers";

vi.mock("./Demo", () => ({
  Demo: () => {
    throw new Error("the landing page failed");
  },
}));

const GUTTER_AND_TOP_PADDING = ["mx-auto", "px-6", "pt-6", "sm:pt-8", "pb-16"];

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
  expect(screen.getByRole("main").className).not.toContain("px-6");
});

test("another route's page gets the same gutter and top padding from main", async () => {
  await renderAt("/sign-in");

  expect(screen.getByRole("main").className.split(" ")).toEqual(
    expect.arrayContaining(GUTTER_AND_TOP_PADDING),
  );
});
