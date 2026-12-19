import { act, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import { unlocking } from "@/test/boardVisionProgress";
import { fakeServer, reply } from "@/test/fakeServer";
import {
  click,
  mainNav,
  networkFailure,
  renderAt,
  session,
  type,
  withSession,
} from "@/test/helpers";
import { APP_NAME } from "@/lib/appName";

function signInWillSucceed() {
  vi.mocked(auth.signInWithPassword).mockImplementation(async () => {
    withSession(session);
    return { data: { user: session.user, session }, error: null };
  });
}

async function signInFromRedirect(redirect: string) {
  signInWillSucceed();
  const router = await renderAt(
    `/sign-in?redirect=${encodeURIComponent(redirect)}`,
  );
  type("Email", "a@example.com");
  type("Password", "correct horse battery");
  click("Sign in");
  await waitFor(() =>
    expect(router.state.location.pathname).not.toBe("/sign-in"),
  );
  return router;
}

test("a signed-out visitor sees the landing page with its own title", async () => {
  const router = await renderAt("/");

  expect(router.state.location.pathname).toBe("/");
  expect(
    screen.getByRole("heading", {
      level: 1,
      name: "Game review for chess.com and Lichess",
    }),
  ).toBeDefined();
  expect(document.title).toBe(APP_NAME);
  expect(
    within(screen.getByRole("banner")).getByRole("link", { name: "Sign in" }),
  ).toBeDefined();
  expect(
    within(screen.getByRole("main")).getByRole("heading", { level: 1 }),
  ).toBeDefined();
  expect(
    within(screen.getByRole("main")).getByRole("button", {
      name: "Import my games",
    }),
  ).toBeDefined();
});

test("focus moves to the heading and the title changes with the page", async () => {
  await renderAt("/sign-in");

  const heading = screen.getByRole("heading", { level: 1, name: "Sign in" });
  expect(document.activeElement).toBe(heading);
  expect(document.title).toBe(`Sign in | ${APP_NAME}`);

  click("Sign in");
  await screen.findByText("Enter your password.");
  screen.getByRole("link", { name: "Create an account" }).click();

  const next = await screen.findByRole("heading", {
    name: "Create your account",
  });
  await waitFor(() => expect(document.activeElement).toBe(next));
  expect(document.title).toBe(`Create your account | ${APP_NAME}`);
});

test.each(["/", "/sign-up", "/sign-in"])(
  "a signed-in visitor to %s goes to /games",
  async (path) => {
    const router = await renderAt(path, session);

    expect(router.state.location.pathname).toBe("/games");
    expect(
      screen.getByRole("heading", { level: 1, name: "Your games" }),
    ).toBeDefined();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
    expect(
      screen.getByRole("link", { name: "Settings" }).getAttribute("href"),
    ).toBe("/settings");
  },
);

test("the wide top bar links Games, Train, Weak spots, Bots, Repertoire, Settings and Sign out, in that order", async () => {
  await renderAt("/games", session);

  const nav = mainNav("wide");
  expect(
    Array.from(screen.getByRole("banner").querySelectorAll("a, button")).map(
      (item) => item.textContent,
    ),
  ).toEqual([
    APP_NAME,
    "Games",
    "Train",
    "Weak spots",
    "Bots",
    "Repertoire",
    "Settings",
    "Sign out",
  ]);
  expect(
    Array.from(nav.querySelectorAll("a")).map((link) =>
      link.getAttribute("href"),
    ),
  ).toEqual([
    "/games",
    "/puzzles",
    "/weaknesses",
    "/bot-games",
    "/repertoire",
    "/settings",
  ]);
});

test("the bottom bar links Games, Train, Weak spots and Bots, then More with Repertoire and Settings after it", async () => {
  await renderAt("/games", session);

  const nav = mainNav("phone");
  expect(
    Array.from(nav.querySelectorAll("a, button")).map(
      (item) => item.textContent,
    ),
  ).toEqual([
    "Games",
    "Train",
    "Weak spots",
    "Bots",
    "More",
    "Repertoire",
    "Settings",
  ]);
  expect(
    Array.from(nav.querySelectorAll("a")).map((link) =>
      link.getAttribute("href"),
    ),
  ).toEqual([
    "/games",
    "/puzzles",
    "/weaknesses",
    "/bot-games",
    "/repertoire",
    "/settings",
  ]);
});

test("the bottom bar is the sibling right after the banner and before the main region", async () => {
  await renderAt("/games", session);

  const banner = screen.getByRole("banner");
  expect(banner.nextElementSibling).toBe(mainNav("phone"));
  expect(mainNav("phone").nextElementSibling).toBe(screen.getByRole("main"));
  expect(within(banner).queryAllByRole("navigation", { name: "Main" })).toEqual(
    [mainNav("wide")],
  );
});

test.each(["wide", "phone"] as const)(
  "the %s bar marks Weak spots on its page",
  async (layout) => {
    fakeServer({
      "GET /weaknesses": () =>
        reply({ games: 0, phases: [], types: [], goals: [] }),
    });
    await renderAt("/weaknesses", session);

    const nav = within(mainNav(layout));
    expect(
      nav
        .getByRole("link", { name: "Weak spots" })
        .getAttribute("aria-current"),
    ).toBe("page");
    expect(
      nav.getByRole("link", { name: "Games" }).getAttribute("aria-current"),
    ).toBeNull();
  },
);

test("the wide bar marks Weak spots and not Repertoire on the weak spots page", async () => {
  fakeServer({
    "GET /weaknesses": () =>
      reply({ games: 0, phases: [], types: [], goals: [] }),
  });
  await renderAt("/weaknesses", session);

  const nav = within(mainNav("wide"));
  expect(
    nav.getByRole("link", { name: "Weak spots" }).getAttribute("aria-current"),
  ).toBe("page");
  expect(
    nav.getByRole("link", { name: "Repertoire" }).getAttribute("aria-current"),
  ).toBeNull();
});

test("the wide bar marks the page you are on", async () => {
  await renderAt("/settings", session);

  const nav = within(mainNav("wide"));
  expect(
    nav.getByRole("link", { name: "Settings" }).getAttribute("aria-current"),
  ).toBe("page");
  expect(
    nav.getByRole("link", { name: "Games" }).getAttribute("aria-current"),
  ).toBeNull();
});

test.each(["wide", "phone"] as const)(
  "the %s bar marks Games on the games page",
  async (layout) => {
    await renderAt("/games", session);

    expect(
      within(mainNav(layout))
        .getByRole("link", { name: "Games" })
        .getAttribute("aria-current"),
    ).toBe("page");
  },
);

test.each(["/sign-in", "/sign-up"])(
  "the top bar leaves out its Sign in link on %s, where the page has its own",
  async (path) => {
    await renderAt(path);

    const banner = within(screen.getByRole("banner"));
    expect(banner.getByRole("link", { name: "chrainer.ai" })).toBeDefined();
    expect(banner.queryByRole("link", { name: "Sign in" })).toBeNull();
    expect(screen.getAllByRole("navigation", { name: "Main" })).toHaveLength(1);
  },
);

test("signed-out pages and the loading band keep one Main navigation and no bottom bar", async () => {
  await renderAt("/forgot-password");

  expect(screen.getAllByRole("navigation", { name: "Main" })).toHaveLength(1);
  expect(
    within(mainNav("wide")).getByRole("link", { name: "Sign in" }),
  ).toBeDefined();
  expect(document.querySelector("[data-tab-bar]")).toBeNull();
  expect(screen.queryByRole("button", { name: /^More/ })).toBeNull();
  expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();

  act(() => {
    const announce = vi.mocked(auth.onAuthStateChange).mock.calls[0][0];
    void announce("SIGNED_IN", session);
  });

  const nav = await screen.findByText("Loading...");
  expect(nav.parentElement).toBe(mainNav("wide"));
  expect(screen.getAllByRole("navigation", { name: "Main" })).toHaveLength(1);
  expect(document.querySelector("[data-tab-bar]")).toBeNull();
});

test.each([
  ["/sign-in", undefined],
  ["/games", session],
])(
  "%s ends with one footer crediting Stockfish, Maia-2 and Lichess",
  async (path, signedIn) => {
    await renderAt(path, signedIn);

    const footer = screen.getByRole("contentinfo");
    expect(footer.textContent).toBe(
      "Reviews by Stockfish, human moves and bots by Maia-2, opening names from Lichess (CC0).",
    );
    expect(within(footer).queryAllByRole("link")).toEqual([]);
  },
);

test("the landing has no shell footer: its closing carries the same credit, so none is lost", async () => {
  await renderAt("/");

  expect(screen.queryByRole("contentinfo")).toBeNull();
  expect(
    within(screen.getByRole("main")).getByText(
      "Reviews by Stockfish, human moves and bots by Maia-2, opening names from Lichess (CC0).",
    ),
  ).toBeDefined();
});

test.each(["/", "/sign-in"])(
  "the top bar on %s sits on the DESIGN.md wrap, with no page width of its own",
  async (path) => {
    await renderAt(path);

    const classes = screen.getByRole("banner").querySelector("nav")?.className;
    expect(classes).toContain("w-[min(100%-3rem,80rem)]");
    expect(classes).toContain("sm:w-[min(100%-6rem,80rem)]");
    expect(classes).toContain("lg:w-[min(100%-10rem,80rem)]");
    expect(classes).not.toContain("max-w-");
  },
);

test.each([
  ["/repertoire", "Your repertoire"],
  ["/repertoire?site=lichess&time_class=blitz", "Your repertoire"],
  ["/weaknesses", "Your weak spots"],
  ["/weaknesses?site=lichess&time_class=blitz", "Your weak spots"],
  ["/bot-games", "Bot games"],
  ["/games?page=3", "Your games"],
  ["/puzzles", "Practice puzzles"],
  ["/puzzles?type=left_piece&phase=endgame", "Practice puzzles"],
  ["/board-vision", "Board vision"],
  ["/board-vision/done", "Session done"],
  [
    "/games?opening=Sicilian+Defense&color=white&site=chesscom&time_class=rapid",
    "Your games",
  ],
])(
  "a signed-out visitor to %s is sent to sign-in and returns to it with its filters",
  async (address, heading) => {
    signInWillSucceed();
    fakeServer({
      "GET /repertoire": () =>
        reply({
          untagged_games: 0,
          left_out: { white: 0, black: 0 },
          white: [],
          black: [],
        }),
      "GET /weaknesses": () =>
        reply({ games: 0, phases: [], types: [], goals: [] }),
      "GET /chess-accounts": () => reply([]),
      "GET /goals": () => reply([]),
      "GET /bot-games": () => reply([]),
      "GET /puzzles": () =>
        reply({ puzzles: [], due: 0, new: 0, next_due_at: null, games: 0 }),
    });
    const router = await renderAt(address);
    expect(router.state.location.pathname).toBe("/sign-in");
    expect(router.state.location.search).toEqual({ redirect: address });

    type("Email", "a@example.com");
    type("Password", "correct horse battery");
    click("Sign in");

    await screen.findByRole("heading", { level: 1, name: heading });
    expect(window.location.pathname + window.location.search).toBe(address);
  },
);

test("a signed-in visitor can use /forgot-password", async () => {
  const router = await renderAt("/forgot-password", session);

  expect(router.state.location.pathname).toBe("/forgot-password");
  expect(
    screen.getByRole("heading", { level: 1, name: "Forgot your password?" }),
  ).toBeDefined();
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
});

test("sign-in returns to the page the visitor came from", async () => {
  const router = await signInFromRedirect("/games?tab=1");

  expect(router.state.location.pathname).toBe("/games");
  expect(window.location.search).toBe("?tab=1");
});

const gameId = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d";

test("a signed-in visitor to a game address sees its page with its own title", async () => {
  const router = await renderAt(`/games/${gameId}`, session);

  expect(router.state.location.pathname).toBe(`/games/${gameId}`);
  const heading = screen.getByRole("heading", { level: 1 });
  expect(heading.textContent).toBe("Game review");
  expect(document.title).toBe(`Game review | ${APP_NAME}`);
  expect(document.activeElement).toBe(heading);
});

test("a signed-out visitor to a game address is sent to sign-in and returns to it", async () => {
  signInWillSucceed();
  const router = await renderAt(`/games/${gameId}?move=3`);
  expect(router.state.location.pathname).toBe("/sign-in");
  expect(router.state.location.search).toEqual({
    redirect: `/games/${gameId}?move=3`,
  });

  type("Email", "a@example.com");
  type("Password", "correct horse battery");
  click("Sign in");

  await screen.findByRole("heading", { level: 1, name: "Game review" });
  expect(router.state.location.pathname).toBe(`/games/${gameId}`);
  expect(window.location.search).toBe("?move=3");
});

test.each([
  "/games/not-an-id",
  "/games/$gameId",
  `/games/${gameId}/extra`,
  `/games/${gameId.toUpperCase()}`,
  `//games/${gameId}`,
])(
  "sign-in drops the look-alike game address %s and goes to /games",
  async (redirect) => {
    const router = await signInFromRedirect(redirect);

    expect(router.state.location.pathname).toBe("/games");
  },
);

test("a signed-in visitor to a bot game address sees its page with its own title", async () => {
  const router = await renderAt(`/bot-games/${gameId}`, session);

  expect(router.state.location.pathname).toBe(`/bot-games/${gameId}`);
  const heading = screen.getByRole("heading", { level: 1 });
  expect(heading.textContent).toBe("Bot game");
  expect(document.title).toBe(`Bot game | ${APP_NAME}`);
  expect(document.activeElement).toBe(heading);
});

test("a signed-out visitor to a bot game address is sent to sign-in and returns to it", async () => {
  signInWillSucceed();
  const router = await renderAt(`/bot-games/${gameId}?move=3`);
  expect(router.state.location.pathname).toBe("/sign-in");
  expect(router.state.location.search).toEqual({
    redirect: `/bot-games/${gameId}?move=3`,
  });

  type("Email", "a@example.com");
  type("Password", "correct horse battery");
  click("Sign in");

  await screen.findByRole("heading", { level: 1, name: "Bot game" });
  expect(router.state.location.pathname).toBe(`/bot-games/${gameId}`);
  expect(window.location.search).toBe("?move=3");
});

test.each([
  "/bot-games/not-an-id",
  "/bot-games/$botGameId",
  `/bot-games/${gameId}/extra`,
  `/bot-games/${gameId.toUpperCase()}`,
  `//bot-games/${gameId}`,
  `/bot-games\\${gameId}`,
])(
  "sign-in drops the look-alike bot game address %s and goes to /games",
  async (redirect) => {
    const router = await signInFromRedirect(redirect);

    expect(router.state.location.pathname).toBe("/games");
  },
);

test("a signed-out visitor to /games is sent to sign-in with a return address", async () => {
  const router = await renderAt("/games");

  expect(router.state.location.pathname).toBe("/sign-in");
  expect(router.state.location.search).toEqual({ redirect: "/games" });
});

test.each([
  "//evil.example",
  "/\\evil.example",
  "https://evil.example",
  "/%2Fevil.example",
  "/\t/[",
  "/nowhere",
  "/auth/callback",
  "/auth/callback#type=recovery&token_hash=placeholder",
  "/auth/./callback",
  "/board-vision/session/fb",
])(
  "sign-in drops the return address %s and goes to /games",
  async (redirect) => {
    const router = await signInFromRedirect(redirect);

    expect(router.state.location.pathname).toBe("/games");
    expect(window.location.href).not.toContain("evil.example/");
  },
);

test("sign-in ignores a return address that is not text", async () => {
  const router = await renderAt("/sign-in?redirect=5");

  expect(router.state.location.pathname).toBe("/sign-in");
  expect(screen.getByRole("heading", { name: "Sign in" })).toBeDefined();
});

test.each([
  "/board-vision/session/zz",
  "/board-vision/session/FW",
  "/board-vision/session/fw%2Fnw",
  "/board-vision/session",
])("%s is not found, with no session page behind it", async (address) => {
  await renderAt(address, session);

  expect(
    screen.getByRole("heading", { level: 1, name: "Page not found" }),
  ).toBeDefined();
});

test("a signed-in visitor to a board vision address sees its page with its own title", async () => {
  await renderAt("/board-vision/session/play", session, unlocking("play"));

  expect(
    screen.getByRole("heading", { level: 1, name: "Play the move" }),
  ).toBeDefined();
  expect(document.title).toBe(`Play the move, openings | ${APP_NAME}`);
});

test("an unknown address shows Page not found with a link home", async () => {
  await renderAt("/nowhere");

  expect(
    screen.getByRole("heading", { level: 1, name: "Page not found" }),
  ).toBeDefined();
  expect(document.title).toBe(`Page not found | ${APP_NAME}`);
  expect(
    screen
      .getByRole("link", { name: "Go to the home page" })
      .getAttribute("href"),
  ).toBe("/");
});

test("signing out ends the session on this device and returns to the landing page", async () => {
  vi.mocked(auth.signOut).mockImplementation(async () => {
    withSession(null);
    return { error: null };
  });
  const router = await renderAt("/games", session);

  click("Sign out");

  await screen.findByRole("heading", {
    name: "Game review for chess.com and Lichess",
  });
  expect(auth.signOut).toHaveBeenCalledWith({ scope: "local" });
  expect(router.state.location.pathname).toBe("/");
  expect(
    within(screen.getByRole("banner")).getByRole("link", { name: "Sign in" }),
  ).toBeDefined();
});

test("signing out still leaves the page when the server cannot be reached", async () => {
  vi.mocked(auth.signOut).mockImplementation(async () => {
    withSession(null);
    return { error: networkFailure() };
  });
  const router = await renderAt("/games", session);

  click("Sign out");

  await screen.findByRole("heading", {
    name: "Game review for chess.com and Lichess",
  });
  expect(router.state.location.pathname).toBe("/");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a sign-out that leaves the session stored says so and keeps the user on the page", async () => {
  vi.mocked(auth.signOut).mockRejectedValue(new TypeError("Failed to fetch"));
  fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });
  const router = await renderAt("/games", session);

  click("Sign out");

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Something went wrong",
  );
  expect(router.state.location.pathname).toBe("/games");
});

test("an unexpected failure shows a plain message, not the exception", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const router = await renderAt("/games", session);
  vi.spyOn(window.history, "replaceState").mockImplementation(() => {
    throw new Error("secret internal detail");
  });

  await router.navigate({ to: "/auth/callback" });

  await screen.findByRole("heading", { name: "Something went wrong" });
  expect(document.body.textContent).not.toContain("secret internal detail");
});
