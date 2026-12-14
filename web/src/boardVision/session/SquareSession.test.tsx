import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { APP_NAME } from "@/lib/appName";
import { fakeServer } from "@/test/fakeServer";
import { session } from "@/test/helpers";
import { getQueryClient, renderAt } from "@/test/helpers";
import {
  asked,
  clock,
  feedback,
  find,
  marked,
  NAME_LABEL,
  other,
  pickOnly,
  square,
  status,
  typeName,
} from "@/test/boardVisionSession";
import { unlocking } from "@/test/boardVisionProgress";
import { CHECK_EVERY_DAYS, dayNumber, type SessionId } from "../mastery";
import { currentProgress } from "../saving";
import { PROGRESS_KEY } from "../useBoardVisionProgress";
import { FLASH_MS } from "./useSquareSession";

const open = (step: SessionId) =>
  renderAt(`/board-vision/session/${step}`, session, unlocking(step));
const hud = () => screen.getByRole("region", { name: "This session" });
const count = () => within(hud()).getByText(/^\d+ of 20$/).textContent;

async function nextPrompt(from: string) {
  await waitFor(() => expect(asked()).not.toBe(from), {
    timeout: FLASH_MS * 4,
  });
}

test("a Find session opens on its heading, with the focus there, a title of its own and a board of squares that say only Square", async () => {
  await open("fw");

  const heading = screen.getByRole("heading", { level: 1 });
  expect(heading.textContent).toBe("Find the square");
  expect(document.activeElement).toBe(heading);
  expect(document.title).toBe(`Find the square, White's side | ${APP_NAME}`);
  expect(screen.getByText("White's side. 20 prompts, no clock.")).toBeDefined();
  expect(within(hud()).getByText("Find")).toBeDefined();
  expect(count()).toBe("1 of 20");
  expect(asked()).toMatch(/^[a-h][1-8]$/);
  expect(screen.getAllByRole("button", { name: "Square" })).toHaveLength(64);
  expect(
    screen.getByRole("group", {
      name: "Board seen from White's side, no coordinates. Arrow keys move between squares, Enter picks.",
    }),
  ).toBeDefined();
  expect(screen.getByRole("button", { name: "End session" })).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Board vision" }).getAttribute("href"),
  ).toBe("/board-vision");
  expect(feedback()).toBe(
    "Answer at your pace. Quick answers, about 3 seconds, count toward mastery.",
  );
  expect(status()).toBe(`Find ${asked()}, 1 of 20.`);
  expect(
    screen.getByText("Tap the square. Arrow keys and Enter work too."),
  ).toBeDefined();
});

test("Black's side shows the board the other way up and says so", async () => {
  await open("fb");

  expect(screen.getByText("Black's side. 20 prompts, no clock.")).toBeDefined();
  expect(
    screen.getByRole("group", { name: /^Board seen from Black's side/ }),
  ).toBeDefined();
  expect(
    screen.getAllByRole("button", { name: "Square" })[0]!.dataset.square,
  ).toBe("h1");
  expect(document.title).toBe(`Find the square, Black's side | ${APP_NAME}`);
});

test("a quick right answer says Right., blinks the square it was on, and moves to the next prompt", async () => {
  clock();
  await open("fw");
  const first = asked();

  find(first);

  expect(feedback()).toBe("Right.");
  expect(count()).toBe("2 of 20");
  expect(asked()).not.toBe(first);
  expect(square(first).dataset.mark).toBe("right");
  expect(status()).toBe(`Right. Find ${asked()}, 2 of 20.`);
  await waitFor(() => expect(square(first).dataset.mark).toBeUndefined());
});

test("a slow right answer shows the time and says quick answers count", async () => {
  const time = clock();
  await open("fw");
  const first = asked();
  time.now = 4200;

  find(first);

  expect(feedback()).toBe("Right, 4.2 s. Quick answers count toward mastery.");
  expect(count()).toBe("2 of 20");
  const item = currentProgress(getQueryClient())!.steps.fw[first]!;
  expect(item.run).toBe(0);
});

test("a miss shows the right square with its name for a moment, then moves on", async () => {
  clock();
  await open("fw");
  const first = asked();
  const wrong = other(first);

  find(wrong);

  expect(feedback()).toBe(
    `Missed. That was ${first}. It comes back in a moment.`,
  );
  expect(square(wrong).dataset.mark).toBe("wrong");
  expect(square(first).dataset.mark).toBe("flash");
  const label = within(square(first)).getByText(first);
  expect(label.getAttribute("aria-hidden")).toBe("true");
  expect(square(first).getAttribute("aria-label")).toBe("Square");
  expect(asked()).toBe(first);
  expect(count()).toBe("1 of 20");

  find(wrong);
  expect(count()).toBe("1 of 20");

  await nextPrompt(first);
  expect(count()).toBe("2 of 20");
  expect(square(first).dataset.mark).toBeUndefined();
  expect(square(wrong).dataset.mark).toBeUndefined();
  expect(feedback()).toBe(
    `Missed. That was ${first}. It comes back in a moment.`,
  );
  expect(status()).toBe(
    `Missed. That was ${first}. It comes back in a moment. Find ${asked()}, 2 of 20.`,
  );
});

test("a missed square comes back three prompts later", async () => {
  clock();
  await open("fw");
  const first = asked();

  find(other(first));
  await nextPrompt(first);
  const second = asked();
  find(second);
  const third = asked();
  find(third);

  expect(count()).toBe("4 of 20");
  expect(asked()).toBe(first);
});

test("the keyboard plays a Find session: arrow keys move the cursor and Enter picks", async () => {
  clock();
  await open("fw");
  const target = asked();
  const cursor = document.querySelector<HTMLElement>("button[tabindex='0']")!;
  cursor.focus();

  fireEvent.keyDown(cursor, { key: "ArrowUp" });

  expect(document.activeElement).toBe(
    square(cursor.dataset.square!.replace(/2$/, "3")),
  );
  fireEvent.click(document.activeElement!);
  expect(feedback()).toMatch(/^(Right|Missed)/);
  expect(target).toMatch(/^[a-h][1-8]$/);
});

test("twenty right answers end the session on the done page, with the focus on its heading", async () => {
  clock();
  await open("fw");

  for (let prompt = 1; prompt <= 20; prompt += 1) {
    expect(count()).toBe(`${prompt} of 20`);
    find(asked());
  }

  const heading = await screen.findByRole("heading", {
    level: 1,
    name: "Session done.",
  });
  expect(document.activeElement).toBe(heading);
  expect(
    screen.getByText("Find the square, White's side. 20 of 20 right."),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { level: 2, name: "What moved up" }),
  ).toBeDefined();
  expect(document.title).toBe(`Session done | ${APP_NAME}`);
});

test("a miss on the last prompt waits out the flash, then ends the session with the square to review", async () => {
  clock();
  await open("fw");
  for (let prompt = 1; prompt < 20; prompt += 1) find(asked());
  const last = asked();

  find(other(last));
  expect(count()).toBe("20 of 20");
  expect(screen.queryByRole("heading", { name: "Session done." })).toBeNull();

  await screen.findByRole(
    "heading",
    { level: 1, name: "Session done." },
    { timeout: 3000 },
  );
  expect(
    screen.getByText("Find the square, White's side. 19 of 20 right."),
  ).toBeDefined();
  expect(
    within(screen.getByRole("region", { name: "Needs review" })).getByText(
      last,
    ),
  ).toBeDefined();
});
test("End session ends it at once and says it ended", async () => {
  clock();
  await open("fw");
  find(asked());
  find(asked());

  fireEvent.click(screen.getByRole("button", { name: "End session" }));

  const heading = await screen.findByRole("heading", {
    level: 1,
    name: "Session ended.",
  });
  expect(document.activeElement).toBe(heading);
  expect(
    screen.getByText("Find the square, White's side. 2 of 2 right."),
  ).toBeDefined();
});

test("a Name session marks a square and takes its name typed as the letter then the number", async () => {
  clock();
  await open("nw");

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Name the square",
  );
  expect(within(hud()).getByText("Name the marked square")).toBeDefined();
  expect(
    screen.getByRole("img", {
      name: "Board with one square marked. Its name is not read out.",
    }),
  ).toBeDefined();
  expect(screen.queryAllByRole("button", { name: "Square" })).toHaveLength(0);
  expect(screen.getByText("Type the letter, then the number.")).toBeDefined();
  const target = marked();
  expect(target).toMatch(/^[a-h][1-8]$/);
  expect(document.body.textContent).not.toMatch(/\b[a-h][1-8]\b/);
  expect(status()).toBe("Name the marked square, 1 of 20.");

  typeName(target);

  expect(feedback()).toBe("Right.");
  expect(count()).toBe("2 of 20");
  expect(marked()).not.toBe("");
});

test("a half-typed name waits for its number, and a bad letter or number is not taken", async () => {
  clock();
  await open("nw");
  const input = screen.getByLabelText(NAME_LABEL) as HTMLInputElement;

  fireEvent.change(input, { target: { value: "z" } });
  expect(input.value).toBe("");
  fireEvent.change(input, { target: { value: "C" } });
  expect(input.value).toBe("c");
  fireEvent.change(input, { target: { value: "c9" } });
  expect(input.value).toBe("c");
  expect(count()).toBe("1 of 20");
});

test("a wrong name flashes the right square with its name, keeps what was typed, then moves on", async () => {
  clock();
  await open("nw");
  const target = marked();
  const wrong = other(target);

  typeName(wrong);

  expect(feedback()).toBe(
    `Missed. That was ${target}. It comes back in a moment.`,
  );
  expect(square(target).dataset.mark).toBe("flash");
  expect(within(square(target)).getByText(target)).toBeDefined();
  expect((screen.getByLabelText(NAME_LABEL) as HTMLInputElement).value).toBe(
    wrong,
  );
  fireEvent.change(screen.getByLabelText(NAME_LABEL), {
    target: { value: "c3" },
  });
  expect((screen.getByLabelText(NAME_LABEL) as HTMLInputElement).value).toBe(
    wrong,
  );

  await waitFor(() => expect(count()).toBe("2 of 20"), {
    timeout: FLASH_MS * 4,
  });
  expect((screen.getByLabelText(NAME_LABEL) as HTMLInputElement).value).toBe(
    "",
  );
});

test("typing a letter or number anywhere on the page goes to the name", async () => {
  clock();
  await open("nw");
  const target = marked();
  const input = screen.getByLabelText(NAME_LABEL) as HTMLInputElement;
  screen.getByRole("button", { name: "End session" }).focus();

  fireEvent.keyDown(document, { key: target[0]! });

  expect(input.value).toBe(target[0]);
  expect(document.activeElement).toBe(input);
  fireEvent.change(input, { target: { value: target } });
  expect(count()).toBe("2 of 20");
});

test("keys that are not part of a name, or are held with a modifier, are left alone", async () => {
  clock();
  await open("nw");
  const input = screen.getByLabelText(NAME_LABEL) as HTMLInputElement;

  fireEvent.keyDown(document, { key: "z" });
  fireEvent.keyDown(document, { key: "9" });
  fireEvent.keyDown(document, { key: "c", ctrlKey: true });
  fireEvent.keyDown(document, { key: "c", metaKey: true });

  expect(input.value).toBe("");
  expect(document.activeElement).not.toBe(input);
});

test("on a phone the name is picked from four choices, and a wrong pick shows the right one", async () => {
  pickOnly();
  clock();
  await open("nw");

  expect(screen.queryByLabelText(NAME_LABEL)).toBeNull();
  expect(screen.getByText("Pick its name below.")).toBeDefined();
  const group = screen.getByRole("group", { name: "Pick the square's name" });
  const choices = within(group).getAllByRole("button");
  expect(choices).toHaveLength(4);
  const target = marked();
  expect(choices.map((choice) => choice.textContent)).toContain(target);

  const wrong = choices.find((choice) => choice.textContent !== target)!;
  fireEvent.click(wrong);

  expect(feedback()).toBe(
    `Missed. That was ${target}. It comes back in a moment.`,
  );
  expect(square(target).dataset.mark).toBe("flash");
  const right = choices.find((choice) => choice.textContent === target)!;
  expect(right.className).toContain("border-ink");
  expect(wrong.className).toContain("border-coral-text");
  await waitFor(() => expect(count()).toBe("2 of 20"), {
    timeout: FLASH_MS * 4,
  });

  const again = within(
    screen.getByRole("group", { name: "Pick the square's name" }),
  );
  fireEvent.click(again.getByRole("button", { name: marked() }));
  expect(feedback()).toBe("Right.");
  expect(count()).toBe("3 of 20");
});

test("a mixed session calls each prompt by its step and does not promise a missed square back", async () => {
  clock();
  vi.spyOn(Math, "random").mockReturnValue(0.3);
  await open("mix");

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Practice",
  );
  expect(
    screen.getByText("Squares from both sides. 20 prompts, no clock."),
  ).toBeDefined();
  expect(document.title).toBe(`Practice | ${APP_NAME}`);
  expect(
    within(hud()).getByText("Name the marked square, White's side"),
  ).toBeDefined();
  const target = marked();

  typeName(other(target));

  expect(feedback()).toBe(`Missed. That was ${target}.`);
});

test("ending a check early after a miss sends a forgotten square back to learning, and the next check waits for the server", async () => {
  clock();
  vi.spyOn(Math, "random").mockReturnValue(0);
  await open("check");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "2-minute check",
  );
  const before = currentProgress(getQueryClient())!;
  const target = asked();
  find(other(target));

  fireEvent.click(screen.getByRole("button", { name: "End session" }));

  await screen.findByRole("heading", { level: 1, name: "Session ended." });
  const after = currentProgress(getQueryClient())!;
  expect(after.checkAt).toBe(before.checkAt);
  expect(after.steps.fw[target]!.state).toBe("learning");
  expect(
    screen.getByRole("heading", { level: 2, name: "Back into practice" }),
  ).toBeDefined();
});

test("a check ended before any answer changes nothing and sends nothing", async () => {
  clock();
  const server = fakeServer({});
  await open("check");
  const before = currentProgress(getQueryClient())!;

  fireEvent.click(screen.getByRole("button", { name: "End session" }));

  await screen.findByRole("heading", { level: 1, name: "Session ended." });
  expect(currentProgress(getQueryClient())).toBe(before);
  expect(server.calls).toHaveLength(0);
});

test.each(["check", "mix"] as const)(
  "after a miss in a %s, Another session starts the step that needs the work instead of a closed practice",
  async (kind) => {
    clock();
    vi.spyOn(Math, "random").mockReturnValue(0);
    await open(kind);
    find(other(asked()));
    fireEvent.click(screen.getByRole("button", { name: "End session" }));
    await screen.findByRole("heading", { level: 1, name: "Session ended." });

    fireEvent.click(screen.getByRole("link", { name: "Another session" }));

    await screen.findByRole("heading", { level: 1, name: "Find the square" });
    expect(screen.queryByText(/^This step opens after/)).toBeNull();
    expect(screen.getByRole("button", { name: "End session" })).toBeDefined();
    expect(asked()).toMatch(/^[a-h][1-8]$/);
  },
);

test("a practice answer moves the check a full interval from today, as the server will", async () => {
  clock();
  vi.spyOn(Math, "random").mockReturnValue(0);
  await open("mix");
  const today = dayNumber(new Date());
  expect(currentProgress(getQueryClient())!.checkAt).toBe(
    today + CHECK_EVERY_DAYS,
  );
  getQueryClient().setQueryData(PROGRESS_KEY, {
    ...currentProgress(getQueryClient())!,
    checkAt: today + 3,
  });
  find(asked());

  expect(currentProgress(getQueryClient())!.checkAt).toBe(
    today + CHECK_EVERY_DAYS,
  );
});

test("the play step opens the Play the move session, not a square session", async () => {
  await open("play");

  expect(
    screen.getByRole("heading", { level: 1, name: "Play the move" }),
  ).toBeDefined();
  expect(screen.queryAllByRole("button", { name: "Square" })).toHaveLength(0);
  expect(screen.getAllByRole("button", { name: "White pawn" })).toHaveLength(8);
});

test("leaving a session leaves nothing running", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    clock();
    await open("fw");
    const first = asked();
    find(other(first));
    fireEvent.click(screen.getByRole("link", { name: "Board vision" }));
    await screen.findByRole("heading", { level: 1, name: "Board vision" });

    await act(async () => {
      await vi.advanceTimersByTimeAsync(FLASH_MS * 2);
    });

    expect(
      screen.getByRole("heading", { level: 1, name: "Board vision" }),
    ).toBeDefined();
  } finally {
    vi.useRealTimers();
  }
});
