import { fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { MOVE_LIST_KEY, setMoveList } from "@/lib/useMoveList";
import { fakeServer, reply } from "@/test/fakeServer";
import { renderAt, session } from "@/test/helpers";

const NAME = "Choose puzzle moves from a list";

async function openSettings() {
  const server = fakeServer({
    "GET /chess-accounts": () => reply([]),
    "GET /goals": () => reply([]),
  });
  await renderAt("/settings", session);
  await waitFor(() => expect(screen.queryByText("Loading...")).toBeNull());
  return server;
}

const box = () =>
  screen.getByRole("checkbox", { name: NAME }) as HTMLInputElement;

test("an Accessibility section sits before the data section, with one box that is off and says it is saved in this browser only", async () => {
  await openSettings();

  const headings = screen
    .getAllByRole("heading", { level: 2 })
    .map((heading) => heading.textContent);
  expect(headings.indexOf("Accessibility")).toBeGreaterThan(-1);
  expect(headings.indexOf("Accessibility")).toBe(
    headings.indexOf("Your data") - 1,
  );
  expect(box().checked).toBe(false);
  expect(box().closest("label")?.textContent).toBe(NAME);
  expect(
    document.getElementById(box().getAttribute("aria-describedby") ?? "")
      ?.textContent,
  ).toBe("Saved in this browser only.");
});

test("ticking the box turns the list on in this browser, and clearing it turns it off", async () => {
  await openSettings();

  fireEvent.click(box());
  expect(box().checked).toBe(true);
  expect(localStorage.getItem(MOVE_LIST_KEY)).toBe("on");

  fireEvent.click(box());
  expect(box().checked).toBe(false);
  expect(localStorage.getItem(MOVE_LIST_KEY)).toBe("off");
});

test("shows the stored choice", async () => {
  setMoveList(true);

  await openSettings();

  expect(box().checked).toBe(true);
});

test("sends nothing to the API when it changes", async () => {
  const server = await openSettings();
  const before = server.calls.length;

  fireEvent.click(box());

  expect(server.calls).toHaveLength(before);
});

test("still ticks for this page load when the browser will not save it", async () => {
  await openSettings();
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new DOMException("full", "QuotaExceededError");
  });

  fireEvent.click(box());

  expect(box().checked).toBe(true);
});
