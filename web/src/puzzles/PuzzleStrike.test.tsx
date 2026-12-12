import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { claimStrike } from "@/components/strike/clock";
import { reply } from "@/test/fakeServer";
import {
  aChecked,
  BEST,
  openPuzzles,
  puzzlesBackend,
  revealed,
  wrongGuess,
} from "@/test/puzzlesServer";

const POST = "POST /puzzles/attempts";
const band = () => document.querySelector("[data-strike='band']");
const sticker = () =>
  document.querySelector<HTMLElement>("[data-strike='sticker']");
const play = (move = BEST) => {
  fireEvent.change(screen.getByRole("combobox", { name: "Your move" }), {
    target: { value: move },
  });
  fireEvent.click(screen.getByRole("button", { name: "Play" }));
};
const answer = () =>
  screen.findByRole("heading", { level: 3, name: "The answer" });
const statusText = () =>
  Array.from(document.querySelectorAll("[role='status']"))
    .map((node) => node.textContent)
    .join(" ");

function reduceMotion() {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: true,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

test("a solved puzzle strikes: the band says SOLVED! inside the board's plate, hidden from everything", async () => {
  puzzlesBackend();
  await openPuzzles();
  expect(band()).toBeNull();
  expect(sticker()).toBeNull();

  play();
  await answer();

  const found = band();
  expect(found?.textContent).toBe("SOLVED!SOLVED!");
  const overlay = found?.closest("[data-strike='overlay']");
  expect(overlay?.getAttribute("aria-hidden")).toBe("true");
  expect(overlay?.hasAttribute("inert")).toBe(true);
  expect(overlay?.classList.contains("pointer-events-none")).toBe(true);
  expect(overlay?.closest(".board-plate")).not.toBeNull();
  expect(overlay?.closest("[role='status']")).toBeNull();
});

test("the settled sticker comes with the answer panel, flat and outside the status line", async () => {
  puzzlesBackend();
  await openPuzzles();

  play();
  const panel = (await answer()).closest("section") as HTMLElement;

  expect(panel.contains(sticker())).toBe(true);
  expect(sticker()?.textContent).toBe("SOLVED");
  expect(sticker()?.getAttribute("aria-hidden")).toBe("true");
  expect(sticker()?.closest("[role='status']")).toBeNull();
  expect(statusText().trim()).toBe("Solved. Your winning chance stays at 62%.");
});

test("a solve after a hint says FOUND IT!", async () => {
  puzzlesBackend();
  await openPuzzles();
  fireEvent.click(screen.getByRole("button", { name: /^Hint:/ }));

  play();
  await answer();

  expect(band()?.textContent).toBe("FOUND IT!FOUND IT!");
  expect(sticker()?.textContent).toBe("FOUND IT");
});

test.each([
  ["a wrong move", wrongGuess],
  ["a revealed answer", revealed],
])("%s has no strike and no sticker", async (_name, checked) => {
  puzzlesBackend({ [POST]: () => reply(checked) });
  await openPuzzles();

  play();
  await waitFor(() => expect(statusText()).not.toBe(""));
  if (checked === revealed) await answer();

  expect(band()).toBeNull();
  expect(sticker()).toBeNull();
});

test("the band goes when it is done, and the sticker stays", async () => {
  puzzlesBackend();
  await openPuzzles();

  play();
  await answer();
  expect(band()).not.toBeNull();

  await waitFor(() => expect(band()).toBeNull(), { timeout: 3000 });
  expect(sticker()).not.toBeNull();
});

test("a second strike inside a second is refused: the answer shows its sticker with no band", async () => {
  puzzlesBackend();
  claimStrike();
  await openPuzzles();

  play();
  await answer();

  expect(band()).toBeNull();
  expect(sticker()?.textContent).toBe("SOLVED");
});

test("under reduced motion the band never mounts, and the sticker fades in", async () => {
  reduceMotion();
  puzzlesBackend();
  await openPuzzles();
  const seen = vi.fn();
  new MutationObserver(() => {
    if (band()) seen();
  }).observe(document.body, { childList: true, subtree: true });

  play();
  await answer();

  expect(band()).toBeNull();
  expect(seen).not.toHaveBeenCalled();
  expect(sticker()?.style.opacity).toBe("0");
  await waitFor(() => expect(sticker()?.style.opacity).toBe("1"));
});

test("with motion allowed the sticker is there at full strength from its first frame", async () => {
  puzzlesBackend();
  await openPuzzles();

  play();
  await answer();

  expect(sticker()?.style.opacity).toBe("1");
});

test("pressing Next takes the band away at once", async () => {
  puzzlesBackend({ [POST]: () => reply(aChecked()) });
  await openPuzzles();

  play();
  await answer();
  expect(band()).not.toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));

  await screen.findByRole("heading", { level: 2, name: "Puzzle 2 of 2" });
  expect(band()).toBeNull();
  expect(sticker()).toBeNull();
});

const scrolledTo = (scroll: { mock: { contexts: unknown[] } }) =>
  scroll.mock.contexts.map((element) => (element as Element).id);

afterEach(() => vi.restoreAllMocks());

test("with a band the heading takes focus without scrolling and the result line waits for the band to end", async () => {
  puzzlesBackend();
  await openPuzzles();
  const focus = vi.spyOn(HTMLElement.prototype, "focus");
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");

  play();
  const heading = await answer();

  expect(document.activeElement).toBe(heading);
  expect(focus.mock.contexts).toContain(heading);
  expect(focus.mock.calls[focus.mock.contexts.indexOf(heading)]).toEqual([
    { preventScroll: true },
  ]);
  expect(scroll).not.toHaveBeenCalled();

  await waitFor(() => expect(band()).toBeNull(), { timeout: 3000 });
  expect(scrolledTo(scroll)).toEqual(["puzzle-result", "puzzle-answer"]);
  expect(scroll.mock.calls).toEqual([
    [{ block: "nearest", behavior: "smooth" }],
    [{ block: "nearest", behavior: "smooth" }],
  ]);
  expect(focus.mock.contexts.filter((el) => el === heading)).toHaveLength(1);
});

test("with no band, focus and the result line scroll as they always did", async () => {
  puzzlesBackend();
  claimStrike();
  await openPuzzles();
  const focus = vi.spyOn(HTMLElement.prototype, "focus");
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");

  play();
  const heading = await answer();

  expect(focus.mock.calls[focus.mock.contexts.indexOf(heading)]).toEqual([]);
  expect(scrolledTo(scroll)).toEqual(["puzzle-result"]);
  expect(scroll.mock.calls[0]).toEqual([
    { block: "nearest", behavior: "smooth" },
  ]);
});

test("under reduced motion focus and the result line scroll as they always did", async () => {
  reduceMotion();
  puzzlesBackend();
  await openPuzzles();
  const focus = vi.spyOn(HTMLElement.prototype, "focus");
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");

  play();
  const heading = await answer();

  expect(focus.mock.calls[focus.mock.contexts.indexOf(heading)]).toEqual([]);
  expect(scroll.mock.calls).toEqual([
    [{ block: "nearest", behavior: "instant" }],
  ]);
});

test("showing the answer and a wrong move scroll as they always did", async () => {
  puzzlesBackend({ [POST]: () => reply(wrongGuess) });
  await openPuzzles();
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");

  play();

  await waitFor(() => expect(scrolledTo(scroll)).toEqual(["puzzle-result"]));
  expect(band()).toBeNull();
});

test("the scroll after the band is skipped when focus has left the heading", async () => {
  puzzlesBackend();
  await openPuzzles();
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");

  play();
  await answer();
  screen.getByRole("button", { name: "Next puzzle" }).focus();
  await waitFor(() => expect(band()).toBeNull(), { timeout: 3000 });

  expect(scroll).not.toHaveBeenCalled();
});

test("pressing Next before the band ends leaves no scroll behind", async () => {
  puzzlesBackend();
  await openPuzzles();
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");

  play();
  await answer();
  fireEvent.click(screen.getByRole("button", { name: "Next puzzle" }));
  await screen.findByRole("heading", { level: 2, name: "Puzzle 2 of 2" });
  await new Promise((resolve) => setTimeout(resolve, 1200));

  expect(scroll).not.toHaveBeenCalled();
});
