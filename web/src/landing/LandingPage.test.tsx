import { cleanup, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderAt } from "@/test/helpers";

function main() {
  return within(screen.getByRole("main"));
}

function wordsAreHidden() {
  const heading = screen.getByRole("heading", { level: 1 });
  return [...heading.querySelectorAll<HTMLElement>("span span")].some((word) =>
    word.style.transform.includes("110%"),
  );
}

test("the hero words enter on the first visit only, and the heading keeps its name", async () => {
  await renderAt("/");
  const name = "Game review for chess.com and Lichess";

  expect(screen.getByRole("heading", { level: 1, name })).toBeDefined();
  expect(wordsAreHidden()).toBe(true);

  cleanup();
  await renderAt("/");

  expect(screen.getByRole("heading", { level: 1, name })).toBeDefined();
  expect(wordsAreHidden()).toBe(false);
});

test("the page has the hero, then puzzles, weak spots, the statement, the questions and the closing", async () => {
  await renderAt("/");

  expect(
    main()
      .getAllByRole("heading", { level: 2 })
      .map((heading) => heading.textContent),
  ).toEqual([
    "Puzzles from your own games",
    "Weak spots and review goals",
    "Stockfish checks every move",
    "Questions",
    "Review your next game against your goal",
  ]);
});

test("the site marks are inline vector shapes, never images", async () => {
  await renderAt("/");

  const page = screen.getByRole("main");
  expect(page.querySelectorAll("img")).toHaveLength(0);
  expect(page.innerHTML).not.toContain("data:");
  expect(page.querySelectorAll("svg[aria-hidden='true'] path").length).toBe(
    page.querySelectorAll("svg path").length,
  );
});

test("the footer line credits the marks and names the trademarks", async () => {
  await renderAt("/");

  expect(
    screen.getByText(/^Lichess and chess\.com marks: Simple Icons \(CC0\)\./)
      .textContent,
  ).toContain("trademarks of their owners");
});

test("the questions are six native details that open one at a time, the first open", async () => {
  await renderAt("/");

  const items = [...screen.getByRole("main").querySelectorAll("details")];

  expect(items).toHaveLength(6);
  expect(items.map((item) => item.getAttribute("name"))).toEqual(
    Array(6).fill("faq"),
  );
  expect(items.map((item) => item.open)).toEqual([
    true,
    false,
    false,
    false,
    false,
    false,
  ]);
  expect(
    items.every((item) => item.firstElementChild?.localName === "summary"),
  ).toBe(true);
  expect(items[0].textContent).toContain("Nothing. Imports, reviews");
});

test("the closing and the footer links go to the sections and the sign-in page", async () => {
  await renderAt("/");

  const links = main()
    .getAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);

  expect(links).toEqual([
    ["Import my games", "/#import"],
    ["chrainer.ai", "/"],
    ["Puzzles", "/#from-your-games"],
    ["Weak spots", "/#weak-spots"],
    ["Review", "/#every-move"],
    ["Questions", "/#faq"],
    ["Sign in", "/sign-in"],
  ]);
});

test("the panels that show the product are described, hold no control of their own and no tab stop", async () => {
  await renderAt("/");
  await main().findByRole("img", { name: /^The puzzle position/ });

  const panels = main().getAllByRole("group", {
    name: /^(?:A puzzle|Weak spots|Goals|The Your data)/,
  });

  expect(panels).toHaveLength(4);
  for (const panel of panels) {
    const stops = [...panel.querySelectorAll("a, button, [tabindex]")].filter(
      (element) => !element.closest("[inert]"),
    );
    expect(stops).toHaveLength(0);
  }
});
