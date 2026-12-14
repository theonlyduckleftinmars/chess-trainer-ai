import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test } from "vitest";
import { signedInClient } from "@/test/boardVisionProgress";
import { failure, fakeServer, reply } from "@/test/fakeServer";
import { skeletonAfter } from "@/test/skeleton";
import { ProgressGate } from "./ProgressGate";

let client: QueryClient;

function show() {
  render(
    <QueryClientProvider client={client}>
      <ProgressGate>
        <p>The hub</p>
      </ProgressGate>
    </QueryClientProvider>,
  );
}

beforeEach(async () => {
  client = (await signedInClient()).client;
});

test("while the progress loads it says so, with a stand-in for the rows", async () => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  fakeServer({
    "GET /board-vision/progress": async () => {
      await held;
      return reply({ items: [], next_check_at: null });
    },
  });

  show();

  const words = screen.getByRole("status");
  expect(words.textContent).toBe("Loading your progress...");
  skeletonAfter(words);
  expect(screen.queryByText("The hub")).toBeNull();

  release();

  expect(await screen.findByText("The hub")).toBeDefined();
  expect(screen.queryByRole("status")).toBeNull();
});

test("a failed load shows the house failure notice, with the request id and no raw code, and Try again loads it", async () => {
  let asked = 0;
  fakeServer({
    "GET /board-vision/progress": () => {
      asked += 1;
      return asked === 1
        ? failure(500, "internal_error", "req-77")
        : reply({ items: [], next_check_at: null });
    },
  });

  show();

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "Something went wrong on our side. Try again later.",
  );
  expect(alert.textContent).toContain("Request ID: req-77");
  expect(alert.textContent).not.toContain("internal_error");
  expect(screen.queryByText("The hub")).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await screen.findByText("The hub")).toBeDefined();
  expect(asked).toBe(2);
});

test("a rate limit says to wait, and offers no retry", async () => {
  fakeServer({
    "GET /board-vision/progress": () => failure(429, "rate_limited"),
  });

  show();

  expect((await screen.findByRole("alert")).textContent).toContain(
    "You've asked for this too often. Try again in a minute.",
  );
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("a reply that does not fit the schema is a failure, never progress", async () => {
  fakeServer({
    "GET /board-vision/progress": () =>
      reply({
        items: [{ skill: "find", side: "white", item: "e4", state: "gold" }],
        next_check_at: null,
      }),
  });

  show();

  await waitFor(() => expect(screen.getByRole("alert")).toBeDefined());
  expect(screen.queryByText("The hub")).toBeNull();
});

test("saved progress that is already here is shown without waiting", async () => {
  const server = fakeServer({});
  client.setQueryData(["board-vision", "progress"], { steps: {}, checkAt: 0 });

  show();

  expect(screen.getByText("The hub")).toBeDefined();
  expect(server.calls).toHaveLength(0);
});
