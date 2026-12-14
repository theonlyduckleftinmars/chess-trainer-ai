import { act, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { mainNav, renderAt, session } from "@/test/helpers";

const bars = (nav: HTMLElement) =>
  [...nav.querySelectorAll("[data-current-bar]")].map((bar) =>
    bar.closest("a, button")?.textContent?.trim(),
  );

test("the top bar draws one bar, inside the link of the page you are on", async () => {
  await renderAt("/puzzles", session);

  expect(bars(mainNav("wide"))).toEqual(["Train"]);
  expect(
    within(mainNav("wide"))
      .getByRole("link", { name: "Train" })
      .getAttribute("aria-current"),
  ).toBe("page");
});

test.each(["/board-vision", "/board-vision/session/fw", "/board-vision/done"])(
  "on %s the bar is in Train, as on the Puzzles page",
  async (path) => {
    await renderAt(path, session);

    expect(bars(mainNav("wide"))).toEqual(["Train"]);
    expect(
      within(mainNav("wide"))
        .getByRole("link", { name: "Train" })
        .getAttribute("aria-current"),
    ).toBe("page");
  },
);

test("the Train link goes to the Puzzles page from every page", async () => {
  await renderAt("/board-vision", session);

  expect(
    within(mainNav("wide"))
      .getByRole("link", { name: "Train" })
      .getAttribute("href"),
  ).toBe("/puzzles");
});

test("the bar moves to the link of the next page and the old link keeps no bar", async () => {
  const router = await renderAt("/games", session);
  expect(bars(mainNav("wide"))).toEqual(["Games"]);

  await act(() => router.navigate({ to: "/weaknesses" }));

  expect(bars(mainNav("wide"))).toEqual(["Weak spots"]);
  expect(
    within(mainNav("wide"))
      .getByRole("link", { name: "Games" })
      .hasAttribute("aria-current"),
  ).toBe(false);
});

test.each([
  ["/settings", "Settings"],
  ["/bot-games", "Bots"],
])("on %s the bar is in %s", async (path, name) => {
  await renderAt(path, session);

  expect(bars(mainNav("wide"))).toEqual([name]);
});

test("the bar is hidden from the accessibility tree and adds nothing to the link names", async () => {
  await renderAt("/games", session);

  const bar = mainNav("wide").querySelector("[data-current-bar]");
  expect(bar?.getAttribute("aria-hidden")).toBe("true");
  expect(
    within(mainNav("wide"))
      .getAllByRole("link")
      .map((link) => link.textContent),
  ).toEqual(["Games", "Train", "Weak spots", "Bots", "Repertoire", "Settings"]);
});

test("Sign out is a button in the band, with a decorative arrow after its label", async () => {
  await renderAt("/games", session);

  const button = screen.getByRole("button", { name: "Sign out" });
  expect(screen.getByRole("banner").contains(button)).toBe(true);
  expect(button.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
});
