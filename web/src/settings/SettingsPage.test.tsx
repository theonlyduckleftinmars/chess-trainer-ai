import {
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { auth } from "@/auth/client";
import {
  aGoal,
  aSync,
  chesscomAccount,
  failure,
  fakeServer,
  page,
  reply,
} from "@/test/fakeServer";
import {
  click,
  getQueryClient,
  mountRouter,
  renderAt,
  session,
  type,
  withSession,
} from "@/test/helpers";
import { APP_NAME } from "@/lib/appName";

type Handlers = Parameters<typeof fakeServer>[0];

async function openSettings(handlers: Handlers = {}) {
  const server = fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
    ...handlers,
  });
  const router = await renderAt("/settings", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());
  return { server, router };
}

function dialogNamed(name: string) {
  return screen.getByRole("dialog", { name });
}

beforeEach(() => {
  vi.mocked(auth.signOut).mockImplementation(async () => {
    withSession(null);
    return { error: null };
  });
});

test("shows the four sections under their own title", async () => {
  await openSettings();

  expect(document.title).toBe(`Settings | ${APP_NAME}`);
  expect(
    screen.getByRole("heading", { level: 1, name: "Settings" }),
  ).toBeDefined();
  for (const name of ["Chess accounts", "Goals", "Password", "Your data"]) {
    expect(screen.getByRole("heading", { level: 2, name })).toBeDefined();
  }
  expect(
    screen.getByRole("link", { name: "Settings" }).getAttribute("href"),
  ).toBe("/settings");
});

test("a signed-out visitor to /settings is sent to sign-in and returns afterwards", async () => {
  const router = await renderAt("/settings");

  expect(router.state.location.pathname).toBe("/sign-in");
  expect(router.state.location.search).toEqual({ redirect: "/settings" });
});

test("a failed load of the accounts shows the message, the request ID and a retry", async () => {
  let up = false;
  const { server } = await openSettings({
    "GET /chess-accounts": () =>
      up ? reply([]) : failure(500, "internal_error", "req-acc"),
  });
  await screen.findByText("Request ID: req-acc");
  up = true;

  click("Try again");

  await waitFor(() =>
    expect(screen.queryByText("Request ID: req-acc")).toBeNull(),
  );
  expect(server.count("GET /chess-accounts")).toBe(2);
});

test("a failed load of the goals shows the message, the request ID and a retry", async () => {
  await openSettings({
    "GET /goals": () => failure(503, "service_unavailable", "req-goals"),
  });

  const notice = await screen.findByText("Request ID: req-goals");
  expect(notice.closest("[role=alert]")?.textContent).toContain(
    "The service is unavailable.",
  );
  expect(screen.getByRole("button", { name: "Try again" })).toBeDefined();
});

test("each site without an account has its own link form", async () => {
  await openSettings();

  expect(screen.getByText("chess.com: not linked.")).toBeDefined();
  expect(screen.getByText("Lichess: not linked.")).toBeDefined();
  expect(screen.getByLabelText("chess.com username")).toBeDefined();
  expect(screen.getByLabelText("Lichess username")).toBeDefined();
});

test("links an account and then shows it with an Unlink button", async () => {
  let linked: unknown[] = [];
  const { server } = await openSettings({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/lichess": () => {
      linked = [
        { site: "lichess", username: "rook_roller", last_synced_at: null },
      ];
      return reply(linked[0]);
    },
  });

  type("Lichess username", "Rook_Roller");
  fireEvent.click(screen.getAllByRole("button", { name: "Link" })[1]);

  await screen.findByText("rook_roller");
  expect(
    server.calls.find((call) => call.key === "PUT /chess-accounts/lichess")
      ?.body,
  ).toEqual({ username: "Rook_Roller" });
  expect(screen.getByRole("button", { name: "Unlink Lichess" })).toBeDefined();
  expect(screen.getByText("chess.com: not linked.")).toBeDefined();
  expect(server.keys()).not.toContain("POST /syncs");
});

test("linking an account says what happens next and links to the games page", async () => {
  let linked: unknown[] = [];
  await openSettings({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/lichess": () => {
      linked = [
        { site: "lichess", username: "rook_roller", last_synced_at: null },
      ];
      return reply(linked[0]);
    },
  });

  type("Lichess username", "rook_roller");
  fireEvent.click(screen.getAllByRole("button", { name: "Link" })[1]);

  const link = await screen.findByRole("link", { name: "Go to Games" });
  expect(link.getAttribute("href")).toBe("/games");
  const note = link.closest("[role=status]");
  expect(note?.textContent).toBe(
    "Linked. Go to Games and press Sync to import.",
  );
});

test("the games page the note points to has a Sync button that starts the import", async () => {
  let linked: unknown[] = [];
  const lichess = {
    site: "lichess",
    username: "rook_roller",
    last_synced_at: null,
  };
  const { server } = await openSettings({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/lichess": () => {
      linked = [lichess];
      return reply(lichess);
    },
    "GET /syncs/latest": () => reply(null),
    "GET /games": () => page([]),
    "POST /syncs": () => reply(aSync({ site: "lichess" }), 202),
  });
  type("Lichess username", "rook_roller");
  fireEvent.click(screen.getAllByRole("button", { name: "Link" })[1]);
  fireEvent.click(await screen.findByRole("link", { name: "Go to Games" }));
  await screen.findByRole("heading", { level: 1, name: "Your games" });
  await waitFor(() =>
    expect(
      (
        screen.getByRole("button", {
          name: "Sync Lichess",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false),
  );

  click("Sync Lichess");

  await waitFor(() => expect(server.count("POST /syncs")).toBe(1));
  expect(server.calls.find((call) => call.key === "POST /syncs")?.body).toEqual(
    { site: "lichess" },
  );
  await screen.findByText("Waiting to start.");
});

test("the note about what happens after linking goes away when the account is unlinked", async () => {
  let linked: unknown[] = [];
  await openSettings({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/lichess": () => {
      linked = [
        { site: "lichess", username: "rook_roller", last_synced_at: null },
      ];
      return reply(linked[0]);
    },
    "DELETE /chess-accounts/lichess": () => {
      linked = [];
      return reply(null);
    },
  });
  type("Lichess username", "rook_roller");
  fireEvent.click(screen.getAllByRole("button", { name: "Link" })[1]);
  await screen.findByRole("link", { name: "Go to Games" });

  click("Unlink Lichess");
  fireEvent.click(
    within(dialogNamed("Unlink Lichess?")).getByRole("button", {
      name: "Unlink",
    }),
  );

  await screen.findByLabelText("Lichess username");
  expect(screen.queryByRole("link", { name: "Go to Games" })).toBeNull();
});

test("checks the username before linking", async () => {
  const { server } = await openSettings();

  type("chess.com username", "a");
  fireEvent.click(screen.getAllByRole("button", { name: "Link" })[0]);

  await screen.findByText(
    "Use 2 to 30 letters, numbers, hyphens or underscores.",
  );
  expect(server.keys()).not.toContain("PUT /chess-accounts/chesscom");
});

test.each([
  [409, "different_username_linked", "A different username is already linked"],
  [422, "invalid_request", "Check what you entered and try again."],
  [429, "rate_limited", "Too many requests."],
  [503, "service_unavailable", "The service is unavailable."],
])(
  "linking refused with %i %s shows its message under that site only",
  async (status, code, text) => {
    await openSettings({
      "PUT /chess-accounts/lichess": () => failure(status, code, "req-link"),
    });

    type("Lichess username", "rook_roller");
    fireEvent.click(screen.getAllByRole("button", { name: "Link" })[1]);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-link");
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(
      within(alert.closest("li") as HTMLElement).getByLabelText(
        "Lichess username",
      ),
    ).toBeDefined();
  },
);

test("only the form that is linking says Linking...", async () => {
  const held = heldDeletion();
  await openSettings({
    "PUT /chess-accounts/lichess": async () => {
      await held.held;
      return failure(503, "service_unavailable");
    },
  });
  type("Lichess username", "rook_roller");

  fireEvent.click(screen.getAllByRole("button", { name: "Link" })[1]);

  const linking = await screen.findByRole("button", { name: "Linking..." });
  expect(screen.getAllByRole("button", { name: "Linking..." })).toHaveLength(1);
  expect(linking.closest("li")).toBe(
    screen.getByLabelText("Lichess username").closest("li"),
  );
  const other = screen.getByRole("button", { name: "Link" });
  expect((other as HTMLButtonElement).disabled).toBe(true);
  expect(linking.getAttribute("aria-busy")).toBe("true");
  expect(other.getAttribute("aria-busy")).toBeNull();
  held.open();
  await screen.findByRole("alert");
});

test("a link refused because another tab linked first keeps its message when the list refreshes", async () => {
  let linked: unknown[] = [];
  await openSettings({
    "GET /chess-accounts": () => reply(linked),
    "PUT /chess-accounts/lichess": () => {
      linked = [
        { site: "lichess", username: "someone_else", last_synced_at: null },
      ];
      return failure(409, "different_username_linked", "req-link");
    },
  });
  type("Lichess username", "rook_roller");

  fireEvent.click(screen.getAllByRole("button", { name: "Link" })[1]);

  await screen.findByText("someone_else");
  const alert = screen.getByRole("alert");
  expect(alert.textContent).toContain("A different username is already linked");
  expect(alert.textContent).toContain("Request ID: req-link");
  expect(screen.getAllByRole("alert")).toHaveLength(1);
});

test("unlinking opens a dialog that says what is lost and Cancel sends nothing", async () => {
  const { server } = await openSettings({
    "GET /chess-accounts": () => reply([chesscomAccount]),
  });

  click("Unlink chess.com");

  const dialog = dialogNamed("Unlink chess.com?");
  expect(dialog.textContent).toContain(
    "deletes the games imported from rook_roller",
  );
  expect(dialog.textContent).toContain("their reviews");
  expect(dialog.textContent).toContain("Your goals stay");
  fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(server.keys()).not.toContain("DELETE /chess-accounts/chesscom");
});

test("closing the dialog with Escape sends nothing", async () => {
  const { server } = await openSettings({
    "GET /chess-accounts": () => reply([chesscomAccount]),
  });
  click("Unlink chess.com");

  fireEvent(dialogNamed("Unlink chess.com?"), new Event("close"));

  expect(screen.queryByRole("dialog")).toBeNull();
  expect(server.keys()).not.toContain("DELETE /chess-accounts/chesscom");
});

test("confirming unlinks the account and shows the link form again", async () => {
  let linked = true;
  const { server } = await openSettings({
    "GET /chess-accounts": () => reply(linked ? [chesscomAccount] : []),
    "DELETE /chess-accounts/chesscom": () => {
      linked = false;
      return reply(null);
    },
  });
  click("Unlink chess.com");

  fireEvent.click(
    within(dialogNamed("Unlink chess.com?")).getByRole("button", {
      name: "Unlink",
    }),
  );

  await screen.findByLabelText("chess.com username");
  expect(server.keys()).toContain("DELETE /chess-accounts/chesscom");
  expect(screen.queryByRole("dialog")).toBeNull();
});

function heldDeletion() {
  let open = () => {};
  const held = new Promise<void>((resolve) => (open = resolve));
  return { open, held };
}

test("focus moves to the Chess accounts heading when confirming Unlink removes the button that opened the dialog", async () => {
  let linked = true;
  await openSettings({
    "GET /chess-accounts": () => reply(linked ? [chesscomAccount] : []),
    "DELETE /chess-accounts/chesscom": () => {
      linked = false;
      return reply(null);
    },
  });
  const opener = screen.getByRole("button", { name: "Unlink chess.com" });
  opener.focus();
  click("Unlink chess.com");
  const confirm = within(dialogNamed("Unlink chess.com?")).getByRole("button", {
    name: "Unlink",
  });
  confirm.focus();

  fireEvent.click(confirm);

  await screen.findByLabelText("chess.com username");
  await waitFor(() =>
    expect(document.activeElement).toBe(
      screen.getByRole("heading", { name: "Chess accounts" }),
    ),
  );
});

test("focus is left alone when the unlink is refused", async () => {
  await openSettings({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "DELETE /chess-accounts/chesscom": () => failure(409, "sync_in_progress"),
  });
  click("Unlink chess.com");

  fireEvent.click(
    within(dialogNamed("Unlink chess.com?")).getByRole("button", {
      name: "Unlink",
    }),
  );

  await screen.findByRole("alert");
  expect(document.activeElement).not.toBe(
    screen.getByRole("heading", { name: "Chess accounts" }),
  );
});

test("while the unlink runs the confirm button says so and the dialog cannot be dismissed", async () => {
  const deletion = heldDeletion();
  await openSettings({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "DELETE /chess-accounts/chesscom": async () => {
      await deletion.held;
      return failure(409, "sync_in_progress");
    },
  });
  click("Unlink chess.com");
  const dialog = dialogNamed("Unlink chess.com?");

  fireEvent.click(within(dialog).getByRole("button", { name: "Unlink" }));

  const working = await within(dialog).findByRole("button", {
    name: "Unlinking...",
  });
  expect((working as HTMLButtonElement).disabled).toBe(true);
  expect(
    (
      within(dialog).getByRole("button", {
        name: "Cancel",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  const escape = new Event("cancel", { cancelable: true });
  fireEvent(dialog, escape);
  expect(escape.defaultPrevented).toBe(true);
  (dialog as HTMLDialogElement).close();
  expect(dialog.hasAttribute("open")).toBe(true);
  deletion.open();
  await screen.findByRole("alert");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("while the unlink runs the focus moves to the dialog instead of a disabled button", async () => {
  const deletion = heldDeletion();
  await openSettings({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "DELETE /chess-accounts/chesscom": async () => {
      await deletion.held;
      return failure(409, "sync_in_progress");
    },
  });
  click("Unlink chess.com");
  const dialog = dialogNamed("Unlink chess.com?");
  const confirm = within(dialog).getByRole("button", { name: "Unlink" });
  confirm.focus();

  fireEvent.click(confirm);

  await within(dialog).findByRole("button", { name: "Unlinking..." });
  expect(document.activeElement).toBe(dialog);
  deletion.open();
  await screen.findByRole("alert");
});

test("Escape closes the unlink dialog when nothing is running", async () => {
  await openSettings({ "GET /chess-accounts": () => reply([chesscomAccount]) });
  click("Unlink chess.com");
  const dialog = dialogNamed("Unlink chess.com?");

  const escape = new Event("cancel", { cancelable: true });
  fireEvent(dialog, escape);
  (dialog as HTMLDialogElement).close();

  expect(escape.defaultPrevented).toBe(false);
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("unlinking during a sync is refused and the page says to wait", async () => {
  await openSettings({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "DELETE /chess-accounts/chesscom": () =>
      failure(409, "sync_in_progress", "req-sync"),
  });
  click("Unlink chess.com");

  fireEvent.click(
    within(dialogNamed("Unlink chess.com?")).getByRole("button", {
      name: "Unlink",
    }),
  );

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Wait for it to finish, then try again.");
  expect(alert.textContent).toContain("Request ID: req-sync");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByText("rook_roller")).toBeDefined();
});

test("lists the goals and says when there are none", async () => {
  await openSettings();
  expect(screen.getByText("No goals yet. Add one below.")).toBeDefined();
});

test("shows each goal with its site, time control and ratings", async () => {
  await openSettings({
    "GET /goals": () =>
      reply([
        aGoal(),
        aGoal({
          site: "lichess",
          time_class: "blitz",
          current_rating: 1500,
          goal_rating: 1700,
        }),
      ]),
  });

  expect(screen.getByText("chess.com Rapid: 850 to 1000")).toBeDefined();
  expect(screen.getByText("Lichess Blitz: 1500 to 1700")).toBeDefined();
});

test("adds a goal", async () => {
  let goals: unknown[] = [];
  const { server } = await openSettings({
    "GET /goals": () => reply(goals),
    "PUT /goals/lichess/bullet": (call) => {
      goals = [
        { site: "lichess", time_class: "bullet", ...(call.body as object) },
      ];
      return reply(goals[0]);
    },
  });

  fireEvent.change(screen.getByLabelText("Site"), {
    target: { value: "lichess" },
  });
  fireEvent.change(screen.getByLabelText("Time control"), {
    target: { value: "bullet" },
  });
  type("Rating now", "1200");
  type("Goal rating", "1400");
  click("Save goal");

  await screen.findByText("Lichess Bullet: 1200 to 1400");
  expect(
    server.calls.find((call) => call.key === "PUT /goals/lichess/bullet")?.body,
  ).toEqual({ current_rating: 1200, goal_rating: 1400 });
});

test("the goal form and the goal list call a chess.com correspondence goal Daily", async () => {
  await openSettings({
    "GET /goals": () =>
      reply([
        aGoal({ time_class: "correspondence" }),
        aGoal({ site: "lichess", time_class: "correspondence" }),
      ]),
  });

  expect(screen.getByText("chess.com Daily: 850 to 1000")).toBeDefined();
  expect(screen.getByText("Lichess Correspondence: 850 to 1000")).toBeDefined();
  const options = () =>
    within(screen.getByLabelText("Time control"))
      .getAllByRole("option")
      .map((option) => option.textContent);
  expect(options()).toContain("Daily");
  expect(options()).not.toContain("Correspondence");
  fireEvent.change(screen.getByLabelText("Site"), {
    target: { value: "lichess" },
  });
  expect(options()).toContain("Correspondence");
  expect(options()).not.toContain("Daily");
});

test("checks the ratings before saving", async () => {
  const { server } = await openSettings();

  type("Rating now", "99");
  type("Goal rating", "abc");
  click("Save goal");

  expect(
    await screen.findAllByText("Enter a rating from 100 to 3500."),
  ).toHaveLength(2);
  expect(server.keys().filter((key) => key.startsWith("PUT"))).toEqual([]);
});

test("changing a goal fills the form with it and saves over it", async () => {
  let goal = aGoal();
  const { server } = await openSettings({
    "GET /goals": () => reply([goal]),
    "PUT /goals/chesscom/rapid": (call) => {
      goal = aGoal(call.body as Record<string, unknown>);
      return reply(goal);
    },
  });

  click("Change chess.com Rapid goal");

  expect(
    screen.getByRole("heading", { name: "Change the chess.com Rapid goal" }),
  ).toBeDefined();
  expect((screen.getByLabelText("Rating now") as HTMLInputElement).value).toBe(
    "850",
  );
  expect((screen.getByLabelText("Goal rating") as HTMLInputElement).value).toBe(
    "1000",
  );
  expect(document.activeElement).toBe(screen.getByLabelText("Site"));
  type("Goal rating", "1100");
  click("Save goal");

  await screen.findByText("chess.com Rapid: 850 to 1100");
  expect(
    server.calls.find((call) => call.key === "PUT /goals/chesscom/rapid")?.body,
  ).toEqual({ current_rating: 850, goal_rating: 1100 });
});

test("saving a goal confirms it to screen readers and returns the form to Add a goal", async () => {
  let goal = aGoal();
  await openSettings({
    "GET /goals": () => reply([goal]),
    "PUT /goals/chesscom/rapid": (call) => {
      goal = aGoal(call.body as Record<string, unknown>);
      return reply(goal);
    },
  });
  click("Change chess.com Rapid goal");
  type("Goal rating", "1100");

  click("Save goal");

  const confirmation = await screen.findByText(
    "Saved the chess.com Rapid goal: 850 to 1100.",
  );
  expect(confirmation.getAttribute("role")).toBe("status");
  expect(screen.getByRole("heading", { name: "Add a goal" })).toBeDefined();
  expect((screen.getByLabelText("Rating now") as HTMLInputElement).value).toBe(
    "",
  );
  expect((screen.getByLabelText("Goal rating") as HTMLInputElement).value).toBe(
    "",
  );
  expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe(
    "chesscom",
  );
});

test("saving a goal from the keyboard leaves the focus on the Goals heading, not on the page", async () => {
  let goal = aGoal();
  await openSettings({
    "GET /goals": () => reply([goal]),
    "PUT /goals/chesscom/rapid": (call) => {
      goal = aGoal(call.body as Record<string, unknown>);
      return reply(goal);
    },
  });
  click("Change chess.com Rapid goal");
  type("Goal rating", "1100");
  const save = screen.getByRole("button", { name: "Save goal" });
  save.focus();

  fireEvent.click(save);

  await screen.findByText("Saved the chess.com Rapid goal: 850 to 1100.");
  await waitFor(() =>
    expect(document.activeElement).toBe(
      screen.getByRole("heading", { name: "Goals" }),
    ),
  );
});

test("the goal confirmation goes away when another goal is chosen to change", async () => {
  let goal = aGoal();
  await openSettings({
    "GET /goals": () => reply([goal]),
    "PUT /goals/chesscom/rapid": (call) => {
      goal = aGoal(call.body as Record<string, unknown>);
      return reply(goal);
    },
  });
  click("Change chess.com Rapid goal");
  type("Goal rating", "1100");
  click("Save goal");
  await screen.findByText("Saved the chess.com Rapid goal: 850 to 1100.");

  click("Change chess.com Rapid goal");

  expect(screen.queryByText(/^Saved the/)).toBeNull();
});

test("removes a goal", async () => {
  let goals = [aGoal()];
  const { server } = await openSettings({
    "GET /goals": () => reply(goals),
    "DELETE /goals/chesscom/rapid": () => {
      goals = [];
      return reply(null);
    },
  });

  click("Remove chess.com Rapid goal");

  await screen.findByText("No goals yet. Add one below.");
  expect(server.keys()).toContain("DELETE /goals/chesscom/rapid");
});

test.each([
  ["save", 422, "invalid_request", "Check what you entered and try again."],
  ["remove", 404, "not_found", "That was already removed."],
  ["remove", 503, "service_unavailable", "The service is unavailable."],
])(
  "a refused goal %s with %i %s shows its message and request ID",
  async (action, status, code, text) => {
    await openSettings({
      "GET /goals": () => reply([aGoal()]),
      "PUT /goals/chesscom/rapid": () => failure(status, code, "req-goal"),
      "DELETE /goals/chesscom/rapid": () => failure(status, code, "req-goal"),
    });
    if (action === "save") {
      type("Rating now", "850");
      type("Goal rating", "1000");
      click("Save goal");
    } else {
      click("Remove chess.com Rapid goal");
    }

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-goal");
  },
);

test("one button emails a password link to the signed-in address", async () => {
  vi.mocked(auth.resetPasswordForEmail).mockResolvedValue({
    data: {},
    error: null,
  });
  await openSettings();

  click("Email me a link to change my password");

  await screen.findByText("If that email has an account, we sent a link.");
  expect(auth.resetPasswordForEmail).toHaveBeenCalledWith("owner@example.com");
  expect(document.querySelector("input[type=password]")).toBeNull();
});

test("the password link cannot be asked for when the session has no email address", async () => {
  fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });
  await renderAt("/settings", {
    ...session,
    user: { ...session.user, id: "user-without-email", email: undefined },
  });

  const button = screen.getByRole("button", {
    name: "Email me a link to change my password",
  });
  expect((button as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(button);
  expect(auth.resetPasswordForEmail).not.toHaveBeenCalled();
});

test("Supabase's too-many-emails answer reads as the same success line", async () => {
  vi.mocked(auth.resetPasswordForEmail).mockResolvedValue({
    data: null,
    error: { code: "over_email_send_rate_limit" },
  } as never);
  await openSettings();

  click("Email me a link to change my password");

  await screen.findByText("If that email has an account, we sent a link.");
});

test.each([
  [
    "over_request_rate_limit",
    "Too many tries. Wait a few minutes and try again.",
  ],
  [
    "something_else",
    "Something went wrong. Check your connection and try again.",
  ],
])("a refused password link with %s says %s", async (code, text) => {
  vi.mocked(auth.resetPasswordForEmail).mockResolvedValue({
    data: null,
    error: { code },
  } as never);
  await openSettings();

  click("Email me a link to change my password");

  expect((await screen.findByRole("alert")).textContent).toBe(text);
  expect(
    screen.queryByText("If that email has an account, we sent a link."),
  ).toBeNull();
});

const downloads: { href: string; download: string }[] = [];
let savedBlob: Blob | undefined;

beforeEach(() => {
  downloads.length = 0;
  savedBlob = undefined;
  URL.createObjectURL = vi.fn((blob: Blob) => {
    savedBlob = blob;
    return "blob:export";
  });
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    downloads.push({ href: this.href, download: this.download });
  });
});

const exported = {
  chess_accounts: [
    { site: "chesscom", username: "rook_roller", last_synced_at: null },
  ],
  games: [],
};

test("says what the download holds, and does not promise everything", async () => {
  await openSettings();

  const note = screen.getByText(/The download is a file with/);
  expect(note.textContent).toBe(
    "The download is a file with your chess accounts, goals, games, reviews and syncs. It does not include your sign-in email.",
  );
  expect(document.body.textContent).not.toMatch(/everything/i);
});

test("downloads the data the API answered, in a file the page names", async () => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(2026, 11, 8, 23, 30) });
  try {
    const { server } = await openSettings({
      "GET /account/export": () => reply(exported),
    });

    click("Download my data");

    await screen.findByText(
      "Download started: chess-coach-export-2026-12-08.json.",
    );
    expect(server.keys()).toContain("GET /account/export");
    expect(downloads).toEqual([
      { href: "blob:export", download: "chess-coach-export-2026-12-08.json" },
    ]);
    expect(JSON.parse(await (savedBlob as Blob).text())).toEqual(exported);
    expect((savedBlob as Blob).type).toBe("application/json");
  } finally {
    vi.useRealTimers();
  }
});

const accountDeleted = "Your account and data were deleted.";
const landingTitle = "Game review for chess.com and Lichess";

async function deleteTheAccount() {
  const { router } = await openSettings({
    "DELETE /account": () => reply(null),
  });
  click("Delete my account");
  type("Type DELETE to confirm", "DELETE");
  fireEvent.click(
    within(dialogNamed("Delete your account?")).getByRole("button", {
      name: "Delete my account",
    }),
  );
  await screen.findByText(accountDeleted);
  return router;
}

test("says the account was deleted once, not again after a reload", async () => {
  await deleteTheAccount();
  cleanup();

  mountRouter();

  await screen.findByRole("heading", { level: 1, name: landingTitle });
  expect(screen.queryByText(accountDeleted)).toBeNull();
});

test("says the account was deleted once, not again after going Back to the landing page", async () => {
  const router = await deleteTheAccount();
  await router.navigate({ to: "/forgot-password" });
  await screen.findByRole("heading", { name: "Forgot your password?" });

  window.history.back();

  await screen.findByRole("heading", { level: 1, name: landingTitle });
  expect(screen.queryByText(accountDeleted)).toBeNull();
});

test("while the deletion runs the confirm button says so and Escape does not close the dialog", async () => {
  const deletion = heldDeletion();
  const { router } = await openSettings({
    "DELETE /account": async () => {
      await deletion.held;
      return reply(null);
    },
  });
  click("Delete my account");
  type("Type DELETE to confirm", "DELETE");
  const dialog = dialogNamed("Delete your account?");

  fireEvent.click(
    within(dialog).getByRole("button", { name: "Delete my account" }),
  );

  const working = await within(dialog).findByRole("button", {
    name: "Deleting...",
  });
  expect((working as HTMLButtonElement).disabled).toBe(true);
  const escape = new Event("cancel", { cancelable: true });
  fireEvent(dialog, escape);
  expect(escape.defaultPrevented).toBe(true);
  (dialog as HTMLDialogElement).close();
  expect(dialog.hasAttribute("open")).toBe(true);
  deletion.open();
  await screen.findByText("Your account and data were deleted.");
  expect(router.state.location.pathname).toBe("/");
});

test.each([
  [429, "rate_limited", "Too many requests."],
  [503, "service_unavailable", "The service is unavailable."],
])(
  "a refused download with %i %s saves nothing and says why",
  async (status, code, text) => {
    await openSettings({
      "GET /account/export": () => failure(status, code, "req-export"),
    });

    click("Download my data");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-export");
    expect(downloads).toEqual([]);
    expect(screen.queryByText(/Download started/)).toBeNull();
  },
);

test.each([
  ["America/Los_Angeles", "2026-12-09T03:00:00Z", "2026-12-08"],
  ["Pacific/Auckland", "2026-12-08T23:30:00Z", "2026-12-09"],
])("names the file after the local date in %s", async (zone, now, date) => {
  vi.stubEnv("TZ", zone);
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(now) });
  try {
    await openSettings({ "GET /account/export": () => reply(exported) });

    click("Download my data");

    await screen.findByText(
      `Download started: chess-coach-export-${date}.json.`,
    );
  } finally {
    vi.useRealTimers();
    vi.unstubAllEnvs();
  }
});

test("an export that does not match the expected shape is a failure, not a file", async () => {
  await openSettings({ "GET /account/export": () => reply([1, 2, 3]) });

  click("Download my data");

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Something went wrong. Check your connection",
  );
  expect(downloads).toEqual([]);
});

test("deleting the account asks for DELETE before the button works", async () => {
  const { server } = await openSettings();
  click("Delete my account");

  const dialog = dialogNamed("Delete your account?");
  expect(dialog.textContent).toContain("permanently deletes your account");
  expect(dialog.textContent).toContain("can't be undone");
  const confirm = within(dialog).getByRole("button", {
    name: "Delete my account",
  });
  expect((confirm as HTMLButtonElement).disabled).toBe(true);
  for (const wrong of ["delete", "DELET", " DELETE", "DELETE "]) {
    type("Type DELETE to confirm", wrong);
    expect((confirm as HTMLButtonElement).disabled).toBe(true);
  }
  type("Type DELETE to confirm", "DELETE");
  expect((confirm as HTMLButtonElement).disabled).toBe(false);
  fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

  expect(screen.queryByRole("dialog")).toBeNull();
  expect(server.keys()).not.toContain("DELETE /account");
});

test("reopening the delete dialog starts with an empty box", async () => {
  await openSettings();
  click("Delete my account");
  type("Type DELETE to confirm", "DELETE");
  fireEvent.click(
    within(dialogNamed("Delete your account?")).getByRole("button", {
      name: "Cancel",
    }),
  );

  click("Delete my account");

  expect(
    (screen.getByLabelText("Type DELETE to confirm") as HTMLInputElement).value,
  ).toBe("");
});

test("deleting the account signs out here, clears the cache and ends on the landing page with one line", async () => {
  const { server, router } = await openSettings({
    "DELETE /account": () => reply(null),
  });
  expect(getQueryClient().getQueryData(["goals"])).toEqual([]);
  click("Delete my account");
  type("Type DELETE to confirm", "DELETE");

  fireEvent.click(
    within(dialogNamed("Delete your account?")).getByRole("button", {
      name: "Delete my account",
    }),
  );

  await screen.findByRole("heading", {
    level: 1,
    name: "Game review for chess.com and Lichess",
  });
  expect(router.state.location.pathname).toBe("/");
  expect(server.keys()).toContain("DELETE /account");
  expect(auth.signOut).toHaveBeenCalledWith({ scope: "local" });
  const lines = screen
    .getAllByRole("status")
    .map((node) => node.textContent)
    .filter(Boolean);
  expect(lines).toEqual(["Your account and data were deleted."]);
  expect(getQueryClient().getQueryData(["goals"])).toBeUndefined();
  expect(getQueryClient().getQueryData(["chess-accounts"])).toBeUndefined();
  expect(
    within(screen.getByRole("banner")).getByRole("link", { name: "Sign in" }),
  ).toBeDefined();
  expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
});

test.each([
  [429, "rate_limited", "Too many requests."],
  [503, "service_unavailable", "The service is unavailable."],
  [500, "internal_error", "Something went wrong on our side."],
])(
  "a refused deletion with %i %s keeps the account and says why",
  async (status, code, text) => {
    const { router } = await openSettings({
      "DELETE /account": () => failure(status, code, "req-delete"),
    });
    click("Delete my account");
    type("Type DELETE to confirm", "DELETE");

    fireEvent.click(
      within(dialogNamed("Delete your account?")).getByRole("button", {
        name: "Delete my account",
      }),
    );

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(text);
    expect(alert.textContent).toContain("Request ID: req-delete");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(router.state.location.pathname).toBe("/settings");
    expect(auth.signOut).not.toHaveBeenCalled();
  },
);

test("a 401 that the refresh cannot fix signs this device out and the page stops showing the account", async () => {
  await openSettings({
    "GET /chess-accounts": () => reply([chesscomAccount]),
    "DELETE /account": () => failure(401, "unauthorized", "req-401"),
  });
  click("Delete my account");
  type("Type DELETE to confirm", "DELETE");

  fireEvent.click(
    within(dialogNamed("Delete your account?")).getByRole("button", {
      name: "Delete my account",
    }),
  );

  await screen.findByRole("heading", { level: 1, name: "You are signed out" });
  expect(auth.refreshSession).toHaveBeenCalledTimes(1);
  expect(auth.signOut).toHaveBeenCalledWith({ scope: "local" });
  expect(screen.queryByText("rook_roller")).toBeNull();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(
    screen
      .getByRole("link", { name: "Sign in again to continue" })
      .getAttribute("href"),
  ).toBe("/sign-in?redirect=%2Fsettings");
});
