import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { namedLinesMeaning } from "@/lib/vocab";
import { failure, reply } from "@/test/fakeServer";
import { click, renderAt, session } from "@/test/helpers";
import { skeletonAfter } from "@/test/skeleton";
import {
  aRepertoire,
  askedFor,
  openRepertoire,
  repertoireBackend,
} from "@/test/repertoireServer";
import { APP_NAME } from "@/lib/appName";

function cells(table: HTMLElement) {
  return within(table)
    .getAllByRole("row")
    .map((row) =>
      Array.from((row as HTMLTableRowElement).cells).map(
        (cell) => cell.textContent,
      ),
    );
}

test("two tables, as White and as Black, give each opening's games, win rate, left-first rate and average exit move", async () => {
  repertoireBackend();
  await openRepertoire();

  expect(
    screen.getByRole("heading", { level: 1, name: "Your repertoire" }),
  ).toBeDefined();
  expect(document.title).toBe(`Your repertoire | ${APP_NAME}`);
  const header = [
    "Opening",
    "Games",
    "Win rate",
    "Left named lines first",
    "Average exit move",
  ];
  expect(cells(screen.getByRole("table", { name: "As White" }))).toEqual([
    header,
    ["Sicilian Defense", "10", "60%", "40%", "6"],
    ["Italian Game", "4", "25%", "n/a", "n/a"],
  ]);
  expect(cells(screen.getByRole("table", { name: "As Black" }))).toEqual([
    header,
    ["Queen's Gambit", "8", "38%", "50%", "5"],
  ]);
  expect(screen.queryByText(/with fewer games/)).toBeNull();
  expect(
    screen.getByText(
      `${namedLinesMeaning} "Left named lines first" is how often you played the first move that left them.`,
    ),
  ).toBeDefined();
});

test("each side's heading names its table, and the mark beside it is hidden from screen readers", async () => {
  repertoireBackend();
  await openRepertoire();

  for (const name of ["As White", "As Black"]) {
    const heading = screen.getByRole("heading", { level: 2, name });
    expect(heading.textContent).toBe(name);
    expect(heading.querySelector("[aria-hidden='true']")).not.toBeNull();
  }
});

test("while it loads the page says so, and the filters are already there", async () => {
  repertoireBackend({ "GET /repertoire": () => new Promise(() => undefined) });
  await renderAt("/repertoire", session);

  expect(screen.getByRole("status").textContent).toBe(
    "Loading your repertoire...",
  );
  expect(screen.getByLabelText("Site")).toBeDefined();
});

test("while it loads the words keep their place and one static table stands in until the answer comes", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  repertoireBackend({
    "GET /repertoire": async () => {
      await held;
      return reply(aRepertoire());
    },
  });
  await renderAt("/repertoire", session);

  const skeleton = skeletonAfter(screen.getByRole("status"));
  expect(skeleton.children).toHaveLength(1);

  release();
  await screen.findByRole("table", { name: "As White" });
  expect(skeleton.isConnected).toBe(false);
});

test("a failed read says what to do, shows the request ID, and Try again reads it again", async () => {
  let failing = true;
  const server = repertoireBackend({
    "GET /repertoire": () =>
      failing
        ? failure(503, "service_unavailable", "req-rep")
        : reply(aRepertoire()),
  });
  await openRepertoire();

  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("The service is unavailable.");
  expect(alert.textContent).toContain("Request ID: req-rep");
  failing = false;
  click("Try again");

  await screen.findByRole("table", { name: "As White" });
  expect(askedFor(server)).toHaveLength(2);
});

test("a rate outside 0 to 1 is a bad response and shows the failed state, not a table", async () => {
  const full = aRepertoire();
  repertoireBackend({
    "GET /repertoire": () =>
      reply({
        ...full,
        white: [{ ...full.white[0], left_book_first: 40 }],
      }),
  });
  await openRepertoire();

  expect(screen.getByRole("alert")).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
});

test("a response with no left-out count is a bad response", async () => {
  repertoireBackend({
    "GET /repertoire": () => reply({ ...aRepertoire(), left_out: undefined }),
  });
  await openRepertoire();

  expect(screen.getByRole("alert")).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
});

test("a row with no games is a bad response, never a NaN rate", async () => {
  const full = aRepertoire();
  repertoireBackend({
    "GET /repertoire": () =>
      reply({
        ...full,
        white: [{ ...full.white[0], games: 0, wins: 0, draws: 0, losses: 0 }],
      }),
  });
  await openRepertoire();

  expect(screen.getByRole("alert")).toBeDefined();
  expect(document.body.textContent).not.toContain("NaN");
});

test("with no games at all it says so and points to the game list", async () => {
  repertoireBackend({
    "GET /repertoire": () =>
      reply(
        aRepertoire({
          white: [],
          black: [],
        }),
      ),
  });
  await openRepertoire();

  expect(screen.getByText("There are no games to show yet.")).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Go to your games" }).getAttribute("href"),
  ).toBe("/games");
  expect(screen.queryByRole("table")).toBeNull();
});

test("with filters on and nothing matching it says so", async () => {
  repertoireBackend({
    "GET /repertoire": () =>
      reply(
        aRepertoire({
          white: [],
          black: [],
        }),
      ),
  });
  await openRepertoire("/repertoire?site=lichess");

  expect(screen.getByText("No openings match these filters")).toBeDefined();
  expect(screen.queryByText("There are no games to show yet.")).toBeNull();
  expect(screen.queryByRole("table")).toBeNull();
});

test("Show all openings clears both filters, asks for every opening and puts the focus on the Site filter", async () => {
  const server = repertoireBackend({
    "GET /repertoire": (call) =>
      reply(
        call.url.searchParams.size > 0
          ? aRepertoire({ white: [], black: [] })
          : aRepertoire(),
      ),
  });
  const router = await openRepertoire(
    "/repertoire?site=lichess&time_class=blitz",
  );
  const title = screen.getByRole("heading", {
    level: 2,
    name: "No openings match these filters",
  });
  expect(title.parentElement?.className).toContain("border-foreground");
  expect(title.parentElement?.className).not.toMatch(/rounded|bg-paper/);
  expect(title.closest("[role=status],[role=alert]")).toBeNull();

  click("Show all openings");

  expect(document.activeElement).toBe(screen.getByLabelText("Site"));
  await screen.findByRole("table", { name: "As White" });
  expect(router.state.location.search).toEqual({});
  expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe("");
  expect(
    (screen.getByLabelText("Time control") as HTMLSelectElement).value,
  ).toBe("");
  expect(askedFor(server)).toEqual([
    { site: "lichess", time_class: "blitz" },
    {},
  ]);
});

test.each([
  [1, "1 game isn't labelled yet. Press Sync."],
  [12, "12 games aren't labelled yet. Press Sync."],
])("%i untagged games read: %s", async (untagged, text) => {
  repertoireBackend({
    "GET /repertoire": () => reply(aRepertoire({ untagged_games: untagged })),
  });
  await openRepertoire();

  expect(screen.getByText(text)).toBeDefined();
  expect(screen.getByRole("table", { name: "As White" })).toBeDefined();
});

test("with every game unlabelled it asks for a Sync and not for games", async () => {
  repertoireBackend({
    "GET /repertoire": () =>
      reply(
        aRepertoire({
          untagged_games: 3,
          white: [],
          black: [],
        }),
      ),
  });
  await openRepertoire();

  expect(
    screen.getByText("3 games aren't labelled yet. Press Sync."),
  ).toBeDefined();
  expect(screen.queryByText("There are no games to show yet.")).toBeNull();
});

test.each([
  [12, "12 more openings with fewer games aren't shown."],
  [1, "1 more opening with fewer games isn't shown."],
])("a table cut at its cap with %i left out says %s", async (count, text) => {
  const full = aRepertoire();
  repertoireBackend({
    "GET /repertoire": () =>
      reply({ ...full, left_out: { white: count, black: 0 } }),
  });
  await openRepertoire();

  expect(screen.getAllByText(/with fewer games/)).toHaveLength(1);
  const note = screen.getByText(text);
  expect(
    screen.getByRole("table", { name: "As White" }).parentElement
      ?.parentElement,
  ).toBe(note.parentElement);
});

test("each color says its own count, and a count of 0 says nothing", async () => {
  const full = aRepertoire();
  repertoireBackend({
    "GET /repertoire": () =>
      reply({ ...full, left_out: { white: 0, black: 3 } }),
  });
  await openRepertoire();

  const black = screen.getByRole("table", { name: "As Black" });
  expect(screen.getAllByText(/with fewer games/)).toHaveLength(1);
  expect(
    screen.getByText("3 more openings with fewer games aren't shown.")
      .parentElement,
  ).toBe(black.parentElement?.parentElement);
});

test("a color with no games says so in place of an empty table", async () => {
  const full = aRepertoire();
  repertoireBackend({
    "GET /repertoire": () => reply({ ...full, black: [] }),
  });
  await openRepertoire();

  expect(screen.getByText("No games as Black.")).toBeDefined();
  expect(screen.queryByRole("table", { name: "As Black" })).toBeNull();
  expect(screen.getByRole("table", { name: "As White" })).toBeDefined();
});

test("the filters ask for what they say, with Daily for chess.com's correspondence", async () => {
  const server = repertoireBackend();
  const router = await openRepertoire();
  expect(askedFor(server)).toEqual([{}]);

  fireEvent.change(screen.getByLabelText("Site"), {
    target: { value: "chesscom" },
  });
  await waitFor(() => expect(askedFor(server)).toHaveLength(2));
  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "correspondence" },
  });
  await waitFor(() => expect(askedFor(server)).toHaveLength(3));

  expect(askedFor(server)).toEqual([
    {},
    { site: "chesscom" },
    { site: "chesscom", time_class: "correspondence" },
  ]);
  expect(router.state.location.search).toEqual({
    site: "chesscom",
    time_class: "correspondence",
  });
  expect(
    within(screen.getByLabelText("Time control"))
      .getAllByRole("option")
      .map((option) => option.textContent),
  ).toEqual([
    "All time controls",
    "Bullet",
    "Blitz",
    "Rapid",
    "Classical",
    "Daily",
  ]);
  expect(
    within(screen.getByLabelText("Site"))
      .getAllByRole("option")
      .map((option) => option.textContent),
  ).toEqual(["All sites", "chess.com", "Lichess"]);

  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "" } });
  await waitFor(() => expect(askedFor(server)).toHaveLength(4));
  expect(askedFor(server)[3]).toEqual({ time_class: "correspondence" });
});

test("filters in the address are used, and ones that fail their check are dropped and never shown", async () => {
  const server = repertoireBackend();
  await openRepertoire("/repertoire?site=lichess&time_class=%3Cb%3Ex");

  expect(askedFor(server)).toEqual([{ site: "lichess" }]);
  expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe(
    "lichess",
  );
  expect(
    (screen.getByLabelText("Time control") as HTMLSelectElement).value,
  ).toBe("");
  expect(document.body.textContent).not.toContain("<b>");
});

test("a row opens the game list for that opening, color, site and time control", async () => {
  const server = repertoireBackend();
  const router = await openRepertoire(
    "/repertoire?site=chesscom&time_class=rapid",
  );

  fireEvent.click(
    within(screen.getByRole("table", { name: "As Black" })).getByRole("link", {
      name: "Queen's Gambit",
    }),
  );

  await screen.findByRole("heading", { level: 1, name: "Your games" });
  expect(router.state.location.pathname).toBe("/games");
  expect(router.state.location.search).toEqual({
    opening: "Queen's Gambit",
    color: "black",
    site: "chesscom",
    time_class: "rapid",
  });
  await waitFor(() =>
    expect(
      server.calls
        .filter((call) => call.key === "GET /games")
        .map((call) => Object.fromEntries(call.url.searchParams)),
    ).toEqual([
      {
        opening: "Queen's Gambit",
        color: "black",
        site: "chesscom",
        time_class: "rapid",
        page: "1",
      },
    ]),
  );
});

test("a row with no filters on opens the list for just its opening and color", async () => {
  repertoireBackend();
  const router = await openRepertoire();

  fireEvent.click(
    within(screen.getByRole("table", { name: "As White" })).getByRole("link", {
      name: "Sicilian Defense",
    }),
  );

  await screen.findByRole("heading", { level: 1, name: "Your games" });
  expect(router.state.location.search).toEqual({
    opening: "Sicilian Defense",
    color: "white",
  });
});
