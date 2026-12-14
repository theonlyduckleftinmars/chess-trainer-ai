import { act, fireEvent, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { mainNav, renderAt, session } from "@/test/helpers";

const more = () =>
  within(mainNav("phone")).getByRole("button", { name: /^More/ });
const panelOf = (button: HTMLElement) =>
  document.getElementById(button.getAttribute("aria-controls") ?? "");

async function openMore(path = "/games") {
  const router = await renderAt(path, session);
  const button = more();
  fireEvent.click(button);
  return { router, button, panel: panelOf(button)! };
}

test("More is a disclosure whose closed panel stays in the page, hidden, right after the button", async () => {
  await renderAt("/games", session);

  const button = more();
  const panel = panelOf(button);
  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(panel?.hidden).toBe(true);
  expect(button.nextElementSibling).toBe(panel);
  expect(button.hasAttribute("aria-haspopup")).toBe(false);
  expect(button.hasAttribute("aria-current")).toBe(false);
  expect(within(mainNav("phone")).queryByRole("menu")).toBeNull();
  expect(button.textContent).toBe("More");
});

test("pressing More opens the panel with Repertoire and Settings, and pressing it again closes it", async () => {
  const { button, panel } = await openMore();

  expect(button.getAttribute("aria-expanded")).toBe("true");
  expect(panel.hidden).toBe(false);
  expect(
    within(panel)
      .getAllByRole("link")
      .map((link) => [link.textContent, link.getAttribute("href")]),
  ).toEqual([
    ["Repertoire", "/repertoire"],
    ["Settings", "/settings"],
  ]);

  fireEvent.click(button);

  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(panel.hidden).toBe(true);
});

test("Escape closes the panel and returns focus to More when focus was inside", async () => {
  const { button, panel } = await openMore();
  act(() => within(panel).getByRole("link", { name: "Settings" }).focus());

  fireEvent.keyDown(document.activeElement!, { key: "Escape" });

  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(button);
});

test("Escape closes the panel without taking focus when focus was elsewhere", async () => {
  const { button } = await openMore();
  const outside = screen.getByRole("button", { name: "Sign out" });
  act(() => outside.focus());
  expect(button.getAttribute("aria-expanded")).toBe("true");

  fireEvent.keyDown(outside, { key: "Escape" });

  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(outside);
});

test("a press outside the panel closes it and leaves focus where it was", async () => {
  const { button } = await openMore();
  act(() => button.focus());

  fireEvent.pointerDown(screen.getByRole("main"));

  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(button);
});

test("a press inside the panel does not close it", async () => {
  const { button, panel } = await openMore();

  fireEvent.pointerDown(within(panel).getByRole("link", { name: "Settings" }));

  expect(button.getAttribute("aria-expanded")).toBe("true");
});

test("tabbing out of the panel closes it and leaves focus on what was tabbed to, while moving inside keeps it open", async () => {
  const { button, panel } = await openMore();
  act(() => button.focus());
  act(() => within(panel).getByRole("link", { name: "Repertoire" }).focus());
  expect(button.getAttribute("aria-expanded")).toBe("true");

  const outside = screen.getByRole("button", { name: "Sign out" });
  act(() => outside.focus());

  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(outside);
});

test("following a link closes the panel and goes to its page", async () => {
  const { router, button, panel } = await openMore("/games");

  fireEvent.click(within(panel).getByRole("link", { name: "Settings" }));

  await screen.findByRole("heading", { level: 1, name: "Settings" });
  expect(router.state.location.pathname).toBe("/settings");
  expect(button.getAttribute("aria-expanded")).toBe("false");
});

test("choosing the link of the page you are on closes the panel and focuses More", async () => {
  const { router, button, panel } = await openMore("/settings");

  fireEvent.click(within(panel).getByRole("link", { name: "Settings" }));

  expect(router.state.location.pathname).toBe("/settings");
  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(button);
});

test("the panel is closed again after the page changes under it", async () => {
  const { router, button } = await openMore("/games");

  await act(() => router.navigate({ to: "/puzzles" }));

  expect(button.getAttribute("aria-expanded")).toBe("false");
});

test.each([
  ["/repertoire", "Repertoire"],
  ["/settings", "Settings"],
])(
  "on %s More shows as current with a hidden note, and its %s link is the current page",
  async (path, name) => {
    const { button, panel } = await openMore(path);

    expect(button.getAttribute("data-current")).toBe("true");
    expect(button.textContent).toBe("More (current page is in More)");
    expect(button.getAttribute("aria-current")).toBeNull();
    expect(
      within(panel).getByRole("link", { name }).getAttribute("aria-current"),
    ).toBe("page");
  },
);

test("on a page outside More the button is not current and has no note", async () => {
  await renderAt("/games", session);

  expect(more().getAttribute("data-current")).toBe("false");
  expect(more().textContent).toBe("More");
});

const barsIn = () =>
  [...mainNav("phone").querySelectorAll("[data-current-bar]")].map((bar) =>
    bar.closest("a, button")?.textContent?.trim(),
  );

test("the bottom bar draws one bar, in the tab of the page you are on, and moves it on navigation", async () => {
  const router = await renderAt("/puzzles", session);
  expect(barsIn()).toEqual(["Train"]);

  await act(() => router.navigate({ to: "/bot-games" }));

  expect(barsIn()).toEqual(["Bots"]);
});

test("the bar of Train follows you from the Puzzles page into Board vision and back out", async () => {
  const router = await renderAt("/puzzles", session);

  await act(() => router.navigate({ to: "/board-vision" }));
  expect(barsIn()).toEqual(["Train"]);
  expect(
    within(mainNav("phone"))
      .getByRole("link", { name: "Train" })
      .getAttribute("aria-current"),
  ).toBe("page");

  await act(() => router.navigate({ to: "/games" }));
  expect(barsIn()).toEqual(["Games"]);
});

test("on a board vision page More is not current", async () => {
  await renderAt("/board-vision", session);

  expect(more().getAttribute("data-current")).toBe("false");
});

test.each([
  ["/repertoire", "More (current page is in More)"],
  ["/settings", "More (current page is in More)"],
])("on %s the bar sits in More, and nowhere else", async (path, name) => {
  await renderAt(path, session);

  expect(barsIn()).toEqual([name]);
});

test("the bar of a tab never reaches the More panel's links", async () => {
  const { panel } = await openMore("/settings");

  expect(panel.querySelector("[data-current-bar]")).toBeNull();
});
