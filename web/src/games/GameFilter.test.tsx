import { fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { aGame, page } from "@/test/fakeServer";
import { gamesBackend, openGames } from "@/test/gamesServer";

const najdorf = {
  eco: "B90",
  name: "Sicilian Defense: Najdorf Variation",
};

function asked(server: ReturnType<typeof gamesBackend>) {
  return server.calls
    .filter((call) => call.key === "GET /games")
    .map((call) => Object.fromEntries(call.url.searchParams));
}

test("the filter in the address goes to the API, and the page names it from the games it got", async () => {
  const server = gamesBackend({
    "GET /games": () => page([aGame({ opening: najdorf })]),
  });
  const address =
    "/games?opening=Sicilian%20Defense&color=white&site=chesscom&time_class=rapid";
  await openGames(address);

  expect(asked(server)).toEqual([
    {
      opening: "Sicilian Defense",
      color: "white",
      site: "chesscom",
      time_class: "rapid",
      page: "1",
      limit: "7",
    },
  ]);
  expect(
    screen.getByText(
      "Filtered by: Sicilian Defense, playing White, chess.com, Rapid",
    ),
  ).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Show all games" }).getAttribute("href"),
  ).toBe("/games");
});

test("an opening in the address that the games don't carry is never shown", async () => {
  gamesBackend({ "GET /games": () => page([aGame({ opening: najdorf })]) });
  await openGames("/games?opening=Made%20Up%20Gambit");

  expect(screen.getByText("Filtered by: Sicilian Defense")).toBeDefined();
  expect(document.body.textContent).not.toContain("Made Up Gambit");
});

test("a filter with no games says so without repeating the address", async () => {
  gamesBackend({ "GET /games": () => page([]) });
  await openGames("/games?opening=Made%20Up%20Gambit&color=black");

  expect(screen.getByText("No games match this filter.")).toBeDefined();
  expect(screen.queryByText("No games yet.")).toBeNull();
  expect(document.body.textContent).not.toContain("Made Up Gambit");
  expect(screen.getByRole("link", { name: "Show all games" })).toBeDefined();
});

test.each([
  "/games?color=purple",
  "/games?site=somewhere",
  "/games?time_class=hyperbullet",
  "/games?opening=",
  `/games?opening=${"x".repeat(121)}`,
  "/games?opening=%00bad",
  "/games?opening=5",
])(
  "a filter that fails its check, %s, is dropped before the API is asked",
  async (address) => {
    const server = gamesBackend({ "GET /games": () => page([aGame()]) });
    await openGames(address);

    expect(asked(server)).toEqual([{ page: "1", limit: "7" }]);
    expect(screen.queryByText(/^Filtered by/)).toBeNull();
  },
);

test("paging keeps the filter and Show all games drops the page with it", async () => {
  const server = gamesBackend({
    "GET /games": () =>
      page([aGame({ opening: najdorf })], { page: 2, total: 14 }),
  });
  const router = await openGames("/games?color=white&page=2");
  expect(asked(server)).toEqual([{ color: "white", page: "2", limit: "7" }]);

  fireEvent.click(screen.getByRole("link", { name: "Go to previous page" }));
  await waitFor(() =>
    expect(asked(server).at(-1)).toEqual({
      color: "white",
      page: "1",
      limit: "7",
    }),
  );
  expect(router.state.location.search).toEqual({ color: "white" });
  fireEvent.click(screen.getByRole("link", { name: "Go to next page" }));
  await waitFor(() =>
    expect(asked(server).at(-1)).toEqual({
      color: "white",
      page: "2",
      limit: "7",
    }),
  );

  fireEvent.click(screen.getByRole("link", { name: "Show all games" }));
  await waitFor(() =>
    expect(asked(server).at(-1)).toEqual({ page: "1", limit: "7" }),
  );
  expect(router.state.location.search).toEqual({});
});

const queensGambit = { eco: "D20", name: "Queen's Gambit Accepted" };
const vantKruijs = { eco: "A00", name: "Van't Kruijs Opening" };

test.each([
  ["/games?color=white", "Filtered by: playing White"],
  ["/games?site=lichess&time_class=blitz", "Filtered by: Lichess, Blitz"],
  ["/games?opening=%00bad&color=black", "Filtered by: playing Black"],
])(
  "the filter line for %s names only what the address filters by",
  async (address, line) => {
    gamesBackend({
      "GET /games": () =>
        page([
          aGame({ opening: queensGambit }),
          aGame({ opening: vantKruijs }),
        ]),
    });
    await openGames(address);

    expect(screen.getByText(/^Filtered by/).firstChild?.textContent).toBe(line);
  },
);

test("the unfiltered list shows no filter line", async () => {
  gamesBackend({ "GET /games": () => page([aGame()]) });
  await openGames();

  expect(screen.queryByText(/^Filtered by/)).toBeNull();
  expect(screen.queryByRole("link", { name: "Show all games" })).toBeNull();
});

test.each(["/games?color=white", "/games?color=white&page=2"])(
  "Show all games is never marked as the current page, at %s",
  async (address) => {
    gamesBackend({
      "GET /games": () => page([aGame({ opening: najdorf })]),
    });
    await openGames(address);

    const link = screen.getByRole("link", { name: "Show all games" });
    expect(link.hasAttribute("aria-current")).toBe(false);
    expect(link.hasAttribute("data-status")).toBe(false);
  },
);

test("Show all games by keyboard leaves the focus on the page heading", async () => {
  gamesBackend({ "GET /games": () => page([aGame({ opening: najdorf })]) });
  await openGames("/games?color=white");
  const link = screen.getByRole("link", { name: "Show all games" });
  link.focus();

  fireEvent.click(link);

  await waitFor(() =>
    expect(screen.queryByRole("link", { name: "Show all games" })).toBeNull(),
  );
  expect(document.activeElement).toBe(
    screen.getByRole("heading", { level: 1, name: "Your games" }),
  );
});

test("Show all games clears the filter", async () => {
  const server = gamesBackend({
    "GET /games": () => page([aGame({ opening: najdorf })]),
  });
  const router = await openGames("/games?color=white");

  fireEvent.click(screen.getByRole("link", { name: "Show all games" }));

  await screen.findByRole("heading", { level: 1, name: "Your games" });
  await waitFor(() =>
    expect(asked(server).at(-1)).toEqual({ page: "1", limit: "7" }),
  );
  expect(router.state.location.search).toEqual({});
});
