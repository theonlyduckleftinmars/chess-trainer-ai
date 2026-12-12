import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { gamesBackend, openGames } from "@/test/gamesServer";

test("a list with no games says so in a title and one line under an ink rule, with no action and no live region", async () => {
  gamesBackend();
  await openGames();

  const title = screen.getByRole("heading", { level: 2, name: "No games yet" });
  const empty = title.parentElement as HTMLElement;

  expect(empty.children).toHaveLength(2);
  expect(empty.className).toContain("border-foreground");
  expect(empty.className).not.toMatch(/rounded|bg-paper|shadow/);
  expect(
    within(empty).getByText(
      "Your rated games show up here after your first sync finishes.",
    ),
  ).toBeDefined();
  expect(within(empty).queryByRole("button")).toBeNull();
  expect(within(empty).queryByRole("link")).toBeNull();
  expect(empty.closest("[role=status],[role=alert],[aria-live]")).toBeNull();
  expect(screen.getAllByRole("button", { name: /^Sync/ })).toHaveLength(1);
});
