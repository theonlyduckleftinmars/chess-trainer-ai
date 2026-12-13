import { screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { LANDING_LINK_KEY } from "@/lib/landingLink";
import { fakeServer, reply } from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";

afterEach(() => {
  sessionStorage.clear();
});

async function openLinkStep() {
  fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });
  await renderAt("/welcome", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());
}

function username() {
  return screen.getByLabelText<HTMLInputElement>("Username");
}

function chosen() {
  return screen
    .getAllByRole<HTMLInputElement>("radio")
    .find((radio) => radio.checked)?.labels?.[0].textContent;
}

test("step 1 starts on chess.com with an empty username when nothing was carried", async () => {
  await openLinkStep();

  expect(chosen()).toBe("chess.com");
  expect(username().value).toBe("");
});

test("a site and username carried from the landing fill step 1, and only fill it", async () => {
  sessionStorage.setItem(
    LANDING_LINK_KEY,
    JSON.stringify({ site: "lichess", username: "rook_roller" }),
  );
  const server = fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });
  await renderAt("/welcome", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());

  expect(chosen()).toBe("Lichess");
  expect(username().value).toBe("rook_roller");
  expect(screen.getByRole("button", { name: "Link and import" })).toBeDefined();
  expect(server.keys().filter((key) => !key.startsWith("GET"))).toEqual([]);
});

test("what was carried is used once: the key is gone after step 1 reads it", async () => {
  sessionStorage.setItem(
    LANDING_LINK_KEY,
    JSON.stringify({ site: "chesscom", username: "pawn-9" }),
  );

  await openLinkStep();

  expect(username().value).toBe("pawn-9");
  expect(sessionStorage.getItem(LANDING_LINK_KEY)).toBeNull();
});

test.each([
  ["not JSON", "{oops"],
  ["an unknown site", '{"site":"chess24","username":"rook_roller"}'],
  ["a bad username", '{"site":"lichess","username":"<b>hi</b>"}'],
])(
  "%s is ignored without a word, and the key is cleared",
  async (_, stored) => {
    sessionStorage.setItem(LANDING_LINK_KEY, stored);

    await openLinkStep();

    expect(chosen()).toBe("chess.com");
    expect(username().value).toBe("");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(sessionStorage.getItem(LANDING_LINK_KEY)).toBeNull();
  },
);

test("step 1 still opens when the storage refuses to be read", async () => {
  const blocked = Object.getOwnPropertyDescriptor(window, "sessionStorage");
  Object.defineProperty(window, "sessionStorage", {
    configurable: true,
    get() {
      throw new DOMException("blocked", "SecurityError");
    },
  });

  try {
    await openLinkStep();

    expect(chosen()).toBe("chess.com");
    expect(username().value).toBe("");
  } finally {
    if (blocked) Object.defineProperty(window, "sessionStorage", blocked);
  }
});
