import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { LANDING_LINK_KEY } from "@/lib/landingLink";
import { click, renderAt, type } from "@/test/helpers";

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

const REASON = "Use 2 to 30 letters, numbers, hyphens or underscores.";

function form() {
  return within(screen.getByRole("main"));
}

test("the site choice starts on Lichess and moves with a click, each with its own mark", async () => {
  await renderAt("/");

  const group = within(screen.getByRole("group", { name: "Site" }));
  const lichess = group.getByRole("button", { name: "Lichess" });
  const chesscom = group.getByRole("button", { name: "chess.com" });

  expect(lichess.getAttribute("aria-pressed")).toBe("true");
  expect(chesscom.getAttribute("aria-pressed")).toBe("false");
  expect(lichess.querySelector("svg path")).not.toBeNull();
  expect(chesscom.querySelector("svg path")).not.toBeNull();
  expect(lichess.querySelector("svg path")?.getAttribute("d")).not.toBe(
    chesscom.querySelector("svg path")?.getAttribute("d"),
  );
  expect(lichess.querySelector("img")).toBeNull();

  fireEvent.click(chesscom);

  expect(lichess.getAttribute("aria-pressed")).toBe("false");
  expect(chesscom.getAttribute("aria-pressed")).toBe("true");
});

test.each(["", " ", "a", "has space", "x".repeat(31), "bad!name"])(
  "a username of %j is refused with the reason, and the page stays put",
  async (value) => {
    const router = await renderAt("/");

    type("Username", value);
    fireEvent.submit(form().getByRole("button", { name: "Import my games" }));

    const reason = await screen.findByText(REASON);
    const input = screen.getByLabelText("Username");
    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect(input.getAttribute("aria-describedby")).toBe(reason.id);
    expect(router.state.location.pathname).toBe("/");
  },
);

test("a valid username says what comes next and goes to sign-up", async () => {
  const router = await renderAt("/");

  type("Username", "rook_roller-9");
  click("Import my games");

  await waitFor(() => expect(router.state.location.pathname).toBe("/sign-up"));
});

test("a username with surrounding spaces is trimmed before it is checked", async () => {
  const router = await renderAt("/");

  type("Username", "  rook_roller  ");
  click("Import my games");

  await waitFor(() => expect(router.state.location.pathname).toBe("/sign-up"));
  expect(screen.queryByText(REASON)).toBeNull();
});

test("a valid submit keeps the site and the trimmed username for sign-up, in this tab only", async () => {
  const router = await renderAt("/");

  fireEvent.click(screen.getByRole("button", { name: "chess.com" }));
  type("Username", "  rook_roller  ");
  click("Import my games");

  await waitFor(() => expect(router.state.location.pathname).toBe("/sign-up"));
  expect(JSON.parse(sessionStorage.getItem(LANDING_LINK_KEY) ?? "")).toEqual({
    site: "chesscom",
    username: "rook_roller",
  });
  expect(localStorage.length).toBe(0);
});

test("a refused username leaves nothing in the storage", async () => {
  await renderAt("/");

  type("Username", "x");
  click("Import my games");

  await screen.findByText(REASON);
  expect(sessionStorage.getItem(LANDING_LINK_KEY)).toBeNull();
});

test("a storage that refuses to write does not stop the visitor from going on to sign-up", async () => {
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new DOMException("blocked", "SecurityError");
  });
  const router = await renderAt("/");

  type("Username", "rook_roller");
  click("Import my games");

  await waitFor(() => expect(router.state.location.pathname).toBe("/sign-up"));
  expect(screen.queryByText(REASON)).toBeNull();
});
