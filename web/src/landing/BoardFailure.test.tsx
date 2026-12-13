import { fireEvent, screen, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { renderAt } from "@/test/helpers";

vi.mock("./DemoBoard", () => {
  throw new Error("the board chunk did not load");
});

test("a board that fails to load leaves the heading, the import form, the goal switch and the answer in place", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  await renderAt("/");

  expect(await screen.findByText("The board did not load.")).toBeDefined();
  expect(
    screen.queryByRole("heading", { name: "Something went wrong" }),
  ).toBeNull();
  expect(
    screen.getByRole("heading", {
      level: 1,
      name: "Game review for chess.com and Lichess",
    }),
  ).toBeDefined();
  expect(
    within(screen.getByRole("main")).getByRole("button", {
      name: "Import my games",
    }),
  ).toBeDefined();
  expect(
    within(screen.getByRole("group", { name: "Pick a goal" })).getAllByRole(
      "radio",
    ),
  ).toHaveLength(3);
  expect(
    screen.getByText(/^Players near 1500 most often play/).textContent,
  ).toContain("b4");

  fireEvent.click(screen.getByRole("radio", { name: "1900" }));

  expect(
    screen.getByText(/^Players near 1900 most often play/).textContent,
  ).toContain("Ne1");
  expect(screen.queryByRole("img", { name: /^Chess board\./ })).toBeNull();
});
