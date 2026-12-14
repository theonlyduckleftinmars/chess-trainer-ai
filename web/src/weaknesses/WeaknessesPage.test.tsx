import { focusManager } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import { APP_NAME } from "@/lib/appName";
import { mistakeTypes, phases } from "@/lib/vocab";
import { failure, reply } from "@/test/fakeServer";
import { goalItems } from "@/test/goalItems";
import { readText } from "@/test/lineText";
import { skeletonAfter } from "@/test/skeleton";
import { click, renderAt, session, withSession } from "@/test/helpers";
import {
  aWeaknesses,
  askedFor,
  gameIds,
  openWeaknesses,
  weaknessesBackend,
} from "@/test/weaknessesServer";
import { phaseNames, typeNames } from "./labels";

function cells(table: HTMLElement) {
  return within(table)
    .getAllByRole("row")
    .map((row) => Array.from((row as HTMLTableRowElement).cells).map(readText));
}

const settle = () => new Promise((done) => setTimeout(done, 50));

afterEach(() => {
  focusManager.setFocused(undefined);
});

async function leaveAndReturn() {
  act(() => focusManager.setFocused(false));
  act(() => focusManager.setFocused(true));
  await settle();
}

test("the phase table gives each phase's moves, its mistakes by severity in words, and its rate per 100 moves", async () => {
  weaknessesBackend();
  await openWeaknesses();

  expect(
    screen.getByRole("heading", { level: 1, name: "Your weak spots" }),
  ).toBeDefined();
  expect(document.title).toBe(`Your weak spots | ${APP_NAME}`);
  expect(cells(screen.getByRole("table", { name: "By phase" }))).toEqual([
    ["Phase", "Your moves", "Mistakes found", "Per 100 moves"],
    ["Opening", "360", "2 inaccuracies, 1 mistakePractice these", "0.8"],
    [
      "Middlegame",
      "744",
      "9 inaccuracies, 12 mistakes, 5 blundersPractice these",
      "3.5",
    ],
    ["Endgame", "0", "None", "n/a"],
  ]);
});

test("the counted figures of the phase table are mono, and its words are not", async () => {
  weaknessesBackend();
  await openWeaknesses();

  const row = within(screen.getByRole("table", { name: "By phase" })).getByRole(
    "row",
    { name: /^Opening/ },
  );
  const [phase, moves, found, rate] = Array.from(
    (row as HTMLTableRowElement).cells,
  );
  expect(moves.className).toContain("font-mono");
  expect(rate.className).toContain("font-mono");
  expect(phase.className).not.toContain("font-mono");
  expect(found.className).not.toContain("font-mono");
});

test("the counts at your goal are mono figures followed by a word", async () => {
  weaknessesBackend();
  await openWeaknesses();

  const row = within(
    screen.getByRole("table", { name: "By type" }),
  ).getAllByRole("row")[1];
  const tags = within(row)
    .getAllByRole("listitem")
    .filter((item) => /rare|also played|unknown/.test(item.textContent ?? ""));
  expect(tags.map((item) => item.firstElementChild?.className)).toEqual([
    expect.stringContaining("font-mono"),
    expect.stringContaining("font-mono"),
    expect.stringContaining("font-mono"),
  ]);
});

test("every severity has a shape hidden from screen readers and a word that is read", async () => {
  weaknessesBackend();
  await openWeaknesses();

  const row = within(screen.getByRole("table", { name: "By phase" })).getByRole(
    "row",
    { name: /^Middlegame/ },
  );
  expect(row.querySelectorAll("[aria-hidden='true']")).toHaveLength(3);
  for (const word of ["9 inaccuracies", "12 mistakes", "5 blunders"]) {
    expect(within(row).getByText(word)).toBeDefined();
  }
});

test("the type table names each type in words, counts it by severity and tags it against the goal", async () => {
  weaknessesBackend();
  await openWeaknesses();

  const table = screen.getByRole("table", { name: "By type" });
  const rows = within(table).getAllByRole("row");
  expect(rows.map(readText)).toEqual([
    "TypeMistakes foundAt your goal",
    "Left a piece to be takenMove 14Move 7Move 314 inaccuracies, 6 mistakes, 3 blundersPractice these8 rare2 also played3 unknown",
    "Missed a checkmateMove 201 mistake, 2 blundersPractice these3 rare",
  ]);
});

test("each example opens its game and names the move number of your move", async () => {
  weaknessesBackend();
  await openWeaknesses();

  const table = screen.getByRole("table", { name: "By type" });
  const [first, second] = within(table).getAllByRole("list", {
    name: "Examples",
  });
  expect(
    within(first)
      .getAllByRole("link")
      .map((link) => [link.textContent, link.getAttribute("href")]),
  ).toEqual([
    ["Move 14", `/games/${gameIds[0]}`],
    ["Move 7", `/games/${gameIds[1]}`],
    ["Move 31", `/games/${gameIds[2]}`],
  ]);
  expect(
    within(second)
      .getAllByRole("link")
      .map((link) => [link.textContent, link.getAttribute("href")]),
  ).toEqual([["Move 20", `/games/${gameIds[3]}`]]);
});

test("an example link opens the game's review", async () => {
  weaknessesBackend();
  const router = await openWeaknesses();

  fireEvent.click(screen.getByRole("link", { name: "Move 7" }));

  await waitFor(() =>
    expect(router.state.location.pathname).toBe(`/games/${gameIds[1]}`),
  );
});

test.each([
  [37, "Based on your 37 newest reviewed games."],
  [1, "Based on your newest reviewed game."],
])("%i reviewed games read: %s", async (games, text) => {
  weaknessesBackend({ "GET /weaknesses": () => reply(aWeaknesses({ games })) });
  await openWeaknesses();

  expect(screen.getByText(text)).toBeDefined();
});

test("the goals the games were judged against are shown in the goal strip", async () => {
  weaknessesBackend({
    "GET /weaknesses": () =>
      reply(
        aWeaknesses({
          goals: [
            {
              site: "chesscom",
              time_class: "rapid",
              current_rating: 850,
              goal_rating: 1000,
            },
            {
              site: "lichess",
              time_class: "blitz",
              current_rating: 900,
              goal_rating: 1100,
            },
          ],
        }),
      ),
  });
  await openWeaknesses();

  expect(goalItems("Goals")).toEqual([
    "chess.com Rapid 850 to 1000",
    "Lichess Blitz 900 to 1100",
  ]);
  expect(screen.queryByText(/With no goal/)).toBeNull();
});

test("with no goal the page says how the moves were judged, points to Settings and drops the goal column", async () => {
  weaknessesBackend({
    "GET /weaknesses": () => reply(aWeaknesses({ goals: [] })),
  });
  await openWeaknesses();

  expect(screen.getByText("No goal set.")).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Set a goal" }).getAttribute("href"),
  ).toBe("/settings");
  expect(
    screen.getByText(/With no goal, your moves are judged at a middle level/),
  ).toBeDefined();
  const table = screen.getByRole("table", { name: "By type" });
  expect(within(table).queryByText("At your goal")).toBeNull();
  expect(within(table).queryByText(/rare/)).toBeNull();
  expect(within(table).getByText("6 mistakes")).toBeDefined();
});

test("with a goal the page explains what rare, also played and unknown mean", async () => {
  weaknessesBackend();
  await openWeaknesses();

  expect(screen.getByText(/Rare means players near your goal/)).toBeDefined();
});

test("a type with only one goal tag shows only that tag", async () => {
  const full = aWeaknesses();
  weaknessesBackend({
    "GET /weaknesses": () =>
      reply({
        ...full,
        types: [
          {
            ...full.types[0],
            also_at_goal: 13,
            rare_at_goal: 0,
            unknown_at_goal: 0,
          },
        ],
      }),
  });
  await openWeaknesses();

  const row = within(
    screen.getByRole("table", { name: "By type" }),
  ).getAllByRole("row")[1];
  expect(
    within(row)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toContain("13 also played");
  expect(within(row).queryByText(/rare|unknown/)).toBeNull();
});

test("while it loads the page says so and the filters are already there", async () => {
  weaknessesBackend({ "GET /weaknesses": () => new Promise(() => undefined) });
  await renderAt("/weaknesses", session);

  expect(screen.getByRole("status").textContent).toBe(
    "Loading your weak spots...",
  );
  expect(screen.getByLabelText("Site")).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
});

test("while it loads the words keep their place and two static tables stand in until the answer comes", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  weaknessesBackend({
    "GET /weaknesses": async () => {
      await held;
      return reply(aWeaknesses());
    },
  });
  await renderAt("/weaknesses", session);

  const skeleton = skeletonAfter(screen.getByRole("status"));
  expect(skeleton.children).toHaveLength(2);

  release();
  await screen.findByRole("table", { name: "By type" });
  expect(skeleton.isConnected).toBe(false);
});

test("with no reviewed games it says so and points to the game list", async () => {
  weaknessesBackend({
    "GET /weaknesses": () =>
      reply({ games: 0, phases: [], types: [], goals: [] }),
  });
  await openWeaknesses();

  expect(
    screen.getByText(/You have no reviewed games yet. Review a game/),
  ).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Go to your games" }).getAttribute("href"),
  ).toBe("/games");
  expect(screen.queryByRole("table")).toBeNull();
  expect(screen.queryByText(/Based on/)).toBeNull();
});

test("with filters on and no reviewed game in them it says so", async () => {
  weaknessesBackend({
    "GET /weaknesses": () =>
      reply({ games: 0, phases: [], types: [], goals: [] }),
  });
  await openWeaknesses("/weaknesses?site=lichess");

  expect(
    screen.getByText(/None of your reviewed games match these filters./),
  ).toBeDefined();
  expect(screen.queryByText(/You have no reviewed games yet/)).toBeNull();
});

test("reviewed games with no flagged move say so and show no empty tables", async () => {
  weaknessesBackend({
    "GET /weaknesses": () => reply(aWeaknesses({ games: 3, types: [] })),
  });
  await openWeaknesses();

  expect(
    screen.getByText("Based on your 3 newest reviewed games."),
  ).toBeDefined();
  expect(
    screen.getByText("No moves were flagged in these games."),
  ).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
});

test("a 503 shows the failed state with the request ID, and the read is not repeated by itself", async () => {
  const server = weaknessesBackend({
    "GET /weaknesses": () => failure(503, "service_unavailable", "req-503"),
  });
  await openWeaknesses();
  await settle();
  await leaveAndReturn();

  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("The service is unavailable.");
  expect(alert.textContent).toContain("Request ID: req-503");
  expect(screen.getByRole("button", { name: "Try again" })).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
  expect(askedFor(server)).toHaveLength(1);
});

test("Try again after a 503 reads it again once", async () => {
  let failing = true;
  const server = weaknessesBackend({
    "GET /weaknesses": () =>
      failing
        ? failure(503, "service_unavailable", "req-503")
        : reply(aWeaknesses()),
  });
  await openWeaknesses();
  failing = false;

  click("Try again");

  await screen.findByRole("table", { name: "By phase" });
  expect(askedFor(server)).toHaveLength(2);
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a 429 says to try again in a minute, shows the request ID and offers no button that would spend the limit", async () => {
  const server = weaknessesBackend({
    "GET /weaknesses": () => failure(429, "rate_limited", "req-429"),
  });
  await openWeaknesses();
  await settle();
  await leaveAndReturn();

  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("Try again in a minute.");
  expect(alert.textContent).toContain("Request ID: req-429");
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  expect(screen.queryByRole("table")).toBeNull();
  expect(askedFor(server)).toHaveLength(1);
});

test.each([
  [500, "internal_error", "Something went wrong on our side."],
  [500, "something_new", "Something went wrong. Check your connection"],
  [422, "invalid_request", "Check what you entered and try again."],
])(
  "a %i %s says %s with the request ID and a Try again button",
  async (status, code, text) => {
    const server = weaknessesBackend({
      "GET /weaknesses": () => failure(status, code, "req-other"),
    });
    await openWeaknesses();

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-other");
    expect(document.body.textContent).not.toContain("The server says");
    expect(screen.getByRole("button", { name: "Try again" })).toBeDefined();
    expect(askedFor(server)).toHaveLength(1);
  },
);

test("a 401 that no refresh can fix signs this device out and shows no weak spots", async () => {
  vi.mocked(auth.signOut).mockImplementation(async () => {
    withSession(null);
    return { error: null };
  });
  weaknessesBackend({
    "GET /weaknesses": () => failure(401, "unauthorized"),
  });
  await renderAt("/weaknesses", session);

  await screen.findByRole("heading", { level: 1, name: "You are signed out" });
  expect(screen.queryByRole("table")).toBeNull();
  expect(
    screen.getByRole("link", { name: "Sign in again to continue" }),
  ).toBeDefined();
});

test.each([
  [
    "a type nobody knows",
    { types: [{ ...aWeaknesses().types[0], type: "fork" }] },
  ],
  ["no goals list", { goals: undefined }],
  ["a negative count", { games: -2 }],
])(
  "%s is a bad response and shows the failed state, not a table",
  async (_, change) => {
    weaknessesBackend({
      "GET /weaknesses": () => reply({ ...aWeaknesses(), ...change }),
    });
    await openWeaknesses();

    expect(screen.getByRole("alert")).toBeDefined();
    expect(screen.queryByRole("table")).toBeNull();
    expect(document.body.textContent).not.toContain("NaN");
  },
);

test("the filters ask for what they say, with Daily for chess.com's correspondence", async () => {
  const server = weaknessesBackend();
  const router = await openWeaknesses();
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
  expect(router.state.location.pathname).toBe("/weaknesses");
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
});

test("filters in the address are used, and ones that fail their check are dropped and never shown", async () => {
  const server = weaknessesBackend();
  await openWeaknesses("/weaknesses?site=lichess&time_class=%3Cb%3Ex");

  expect(askedFor(server)).toEqual([{ site: "lichess" }]);
  expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe(
    "lichess",
  );
  expect(
    (screen.getByLabelText("Time control") as HTMLSelectElement).value,
  ).toBe("");
  expect(document.body.textContent).not.toContain("<b>");
});

test("the page names its two tables with headings", async () => {
  weaknessesBackend();
  await openWeaknesses();

  expect(
    screen
      .getAllByRole("heading", { level: 2 })
      .map((heading) => heading.textContent),
  ).toEqual(["By phase", "By type"]);
});

test.each([
  ["with results", undefined],
  ["with no reviewed games", { games: 0, phases: [], types: [], goals: [] }],
])("the page links to the puzzles %s", async (_, data) => {
  weaknessesBackend(data ? { "GET /weaknesses": () => reply(data) } : {});
  await openWeaknesses();

  expect(
    screen.getByRole("link", { name: "Practice puzzles" }).getAttribute("href"),
  ).toBe("/puzzles");
});

function practiceLinks(table: string) {
  return within(screen.getByRole("table", { name: table }))
    .getAllByRole("link", { name: /^Practice these/ })
    .map((link) => ({
      name: link.getAttribute("aria-label"),
      text: link.textContent,
      href: link.getAttribute("href") ?? "",
      cell: link.closest("td, th")?.localName,
    }));
}

const allTypes = mistakeTypes.map((type) => ({
  type,
  flagged: { inaccuracy: 1, mistake: 0, blunder: 0 },
  also_at_goal: 0,
  rare_at_goal: 0,
  unknown_at_goal: 1,
  examples: [{ game_id: gameIds[0], half_move: 27 }],
}));
const allPhases = phases.map((phase) => ({
  phase,
  your_moves: 100,
  flagged: { inaccuracy: 1, mistake: 0, blunder: 0 },
}));

test("each phase row and each type row with flagged moves links to its own puzzles, from a data cell and not the row header", async () => {
  weaknessesBackend({
    "GET /weaknesses": () =>
      reply(aWeaknesses({ phases: allPhases, types: allTypes })),
  });
  await openWeaknesses();

  expect(practiceLinks("By phase")).toEqual(
    phases.map((phase) => ({
      name: `Practice these: ${phaseNames[phase]}`,
      text: "Practice these",
      href: `/puzzles?phase=${phase}`,
      cell: "td",
    })),
  );
  expect(practiceLinks("By type")).toEqual(
    mistakeTypes.map((type) => ({
      name: `Practice these: ${typeNames[type]}`,
      text: "Practice these",
      href: `/puzzles?type=${type}`,
      cell: "td",
    })),
  );
});

test("a practice link carries only its own row's filter", async () => {
  weaknessesBackend({
    "GET /weaknesses": () =>
      reply(aWeaknesses({ phases: allPhases, types: allTypes })),
  });
  await openWeaknesses();

  const filters = [...practiceLinks("By phase"), ...practiceLinks("By type")]
    .map((link) => new URL(link.href, "http://x"))
    .map((url) => [...url.searchParams.entries()]);
  expect(filters).toEqual([
    ...phases.map((phase) => [["phase", phase]]),
    ...mistakeTypes.map((type) => [["type", type]]),
  ]);
});

test("a row with no flagged moves has no practice link, and the top link stays", async () => {
  weaknessesBackend();
  await openWeaknesses();

  expect(practiceLinks("By phase").map((link) => link.name)).toEqual([
    "Practice these: Opening",
    "Practice these: Middlegame",
  ]);
  expect(practiceLinks("By type").map((link) => link.name)).toEqual([
    "Practice these: Left a piece to be taken",
    "Practice these: Missed a checkmate",
  ]);
  expect(
    screen.getByRole("link", { name: "Practice puzzles" }).getAttribute("href"),
  ).toBe("/puzzles");
});

test("a practice link opens the puzzles filtered to its row", async () => {
  weaknessesBackend();
  const router = await openWeaknesses();

  fireEvent.click(
    screen.getByRole("link", { name: "Practice these: Middlegame" }),
  );

  await waitFor(() => expect(router.state.location.pathname).toBe("/puzzles"));
  expect(router.state.location.search).toEqual({ phase: "middlegame" });
});
