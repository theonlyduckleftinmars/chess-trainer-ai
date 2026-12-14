import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { generalMessage } from "@/auth/messages";
import { failure, reply } from "@/test/fakeServer";
import { click } from "@/test/helpers";
import { PANEL, panel, showMistake } from "@/test/reviewDom";
import {
  aReviewedGame,
  callsTo,
  openReview,
  REVIEWED_ID,
  reviewBackend,
} from "@/test/reviewServer";
import { reviewedGame } from "@/test/reviewedGame";
import { AI_LABEL, AI_SENDS } from "./Explain";
import { splitExplanation } from "./labels";

const GET = `GET /games/${REVIEWED_ID}`;
const POST = `POST /games/${REVIEWED_ID}/explanations`;
const BUTTON = "Explain in plain words";
const FIRST = reviewedGame.flagged[0];
const SECOND = reviewedGame.flagged[1];
const lead = (move: typeof FIRST) => splitExplanation(move.explanation).lead;
const TEXT = "Moving the knight to d5 gave your opponent a free capture.";

const available = aReviewedGame({ llm_available: true });

function answered(
  text: string,
  source = "llm",
  reason: string | null = null,
  half_move = FIRST.half_move,
) {
  return () => reply({ half_move, text, source, reason });
}

function button() {
  return screen.getByRole("button", { name: BUTTON }) as HTMLButtonElement;
}

function withStored(text: string | null, llm_available = true) {
  return aReviewedGame({
    llm_available,
    flagged: reviewedGame.flagged.map((move, at) =>
      at === 0 ? { ...move, llm_explanation: text } : move,
    ),
  });
}

test("shows no button and no line about sending when no provider is set up", async () => {
  reviewBackend();
  await openReview();

  expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
  expect(screen.queryByText(AI_SENDS)).toBeNull();
  expect(document.querySelector("[aria-live='polite']")).toBeNull();
});

test("offers the button on a flagged move, with the line about what it sends read as its description", async () => {
  reviewBackend(available);
  await openReview();

  const id = button().getAttribute("aria-describedby");
  expect(document.getElementById(id ?? "")?.textContent).toBe(AI_SENDS);
  expect(button().disabled).toBe(false);
  expect(button().getAttribute("aria-busy")).toBeNull();
  expect(panel().getByText(lead(FIRST))).toBeDefined();
});

test("asks for this move, shows the button as pending while it waits, and then the answer as plain text with its label", async () => {
  let release: (() => void) | undefined;
  const server = reviewBackend(available, {
    [POST]: () =>
      new Promise((resolve) => {
        release = () => resolve(answered(TEXT)());
      }),
  });
  await openReview();

  click(BUTTON);

  await waitFor(() => expect(button().disabled).toBe(true));
  expect(button().getAttribute("aria-busy")).toBe("true");
  expect(document.querySelectorAll("[aria-busy]")).toHaveLength(1);
  expect(callsTo(server, POST)[0].body).toEqual({ half_move: FIRST.half_move });
  release?.();

  const text = await screen.findByText(TEXT);
  expect(screen.getByText(AI_LABEL)).toBeDefined();
  expect(text.closest("[aria-live]")?.getAttribute("aria-live")).toBe("polite");
  expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
  expect(screen.queryByText(AI_SENDS)).toBeNull();
  expect(callsTo(server, GET)).toHaveLength(1);
});

test("shows an answer that looks like markup letter for letter, and makes no element from it", async () => {
  const markup =
    '<b>Nd5</b> <img src="x" onerror="alert(1)"> &amp; <script>alert(1)</script> [link](http://x.test)';
  reviewBackend(available, { [POST]: answered(markup) });
  await openReview();

  click(BUTTON);

  const text = await screen.findByText(markup);
  expect(text.tagName).toBe("P");
  expect(text.children).toHaveLength(0);
  const region = screen.getByRole("region", { name: PANEL });
  expect(region.querySelector("b, img, script, a")).toBeNull();
  expect(region.innerHTML).toContain("&lt;b&gt;Nd5&lt;/b&gt;");
});

test("shows an answer that was stored, with its label, without a button or a call", async () => {
  const server = reviewBackend(withStored(TEXT));
  await openReview();

  expect(panel().getByText(TEXT)).toBeDefined();
  expect(panel().getByText(AI_LABEL)).toBeDefined();
  expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
  expect(callsTo(server, POST)).toHaveLength(0);
});

test("still shows a stored answer when explanations have since been switched off", async () => {
  reviewBackend(withStored(TEXT, false));
  await openReview();

  expect(panel().getByText(TEXT)).toBeDefined();
  expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
});

test.each([
  ["timeout", "The AI service isn't available right now"],
  ["busy", "The AI service isn't available right now"],
  ["rate_limited", "The AI service isn't available right now"],
  ["unavailable", "The AI service isn't available right now"],
  ["provider_error", "The AI service isn't available right now"],
  ["bad_answer", "The AI's answer didn't pass our checks"],
  ["check_move", "The AI's answer didn't pass our checks"],
  ["check_word", "The AI's answer didn't pass our checks"],
  ["no_provider", "We couldn't get an AI explanation for this move"],
  ["something_new", "We couldn't get an AI explanation for this move"],
])(
  "keeps the standard explanation and says why when the answer is the template, for %s",
  async (reason, said) => {
    const server = reviewBackend(available, {
      [POST]: answered(FIRST.explanation, "template", reason),
    });
    await openReview();

    click(BUTTON);

    const note = await screen.findByText(
      (content) => content.startsWith(said) && content.includes("standard"),
    );
    expect(note.closest("[aria-live]")?.getAttribute("aria-live")).toBe(
      "polite",
    );
    expect(panel().getAllByText(lead(FIRST))).toHaveLength(1);
    expect(screen.queryByText(AI_LABEL)).toBeNull();
    expect(button().disabled).toBe(false);
    expect(callsTo(server, GET)).toHaveLength(1);
  },
);

test("replaces the note with the answer when a second try works", async () => {
  let tries = 0;
  const server = reviewBackend(available, {
    [POST]: () =>
      ++tries === 1
        ? answered(FIRST.explanation, "template", "timeout")()
        : answered(TEXT)(),
  });
  await openReview();

  click(BUTTON);
  await screen.findByText(/^The AI service isn't available/);
  click(BUTTON);

  await screen.findByText(TEXT);
  expect(screen.queryByText(/^The AI service isn't available/)).toBeNull();
  expect(callsTo(server, POST)).toHaveLength(2);
});

test.each([
  [
    429,
    "daily_explanation_limit_reached",
    "You've reached today's limit for AI explanations. They start again tomorrow (UTC).",
    1,
  ],
  [404, "not_found", "That was already removed. Reload the page.", 2],
  [
    422,
    "not_flagged",
    "That move is no longer one of this game's mistakes. Reload the page.",
    2,
  ],
  [429, "rate_limited", "Too many requests. Wait a moment and try again.", 1],
  [503, "service_unavailable", "The service is unavailable.", 1],
  [500, "internal_error", "Something went wrong on our side.", 1],
])(
  "shows a %s answer (%s) with its request ID, keeps the button, and reads the game again only when the move is stale",
  async (status, code, message, reads) => {
    const server = reviewBackend(available, {
      [POST]: () => failure(status, code, "req-explain"),
    });
    await openReview();

    click(BUTTON);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(message);
    expect(alert.textContent).toContain("Request ID: req-explain");
    expect(button().disabled).toBe(false);
    await waitFor(() => expect(callsTo(server, GET)).toHaveLength(reads));
  },
);

test("says the server could not be reached when the request fails outright", async () => {
  reviewBackend(available, {
    [POST]: () => {
      throw new TypeError("Failed to fetch");
    },
  });
  await openReview();

  click(BUTTON);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("We couldn't reach the server.");
  expect(button().disabled).toBe(false);
});

test("refuses an answer that is not in the agreed shape, with the general message", async () => {
  reviewBackend(available, { [POST]: answered(TEXT, "human") });
  await openReview();

  click(BUTTON);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(generalMessage);
  expect(screen.queryByText(TEXT)).toBeNull();
});

test("keeps each answer with its own move: another mistake offers its own button, and the answer is there when you come back", async () => {
  const server = reviewBackend(available, { [POST]: answered(TEXT) });
  await openReview();
  click(BUTTON);
  await screen.findByText(TEXT);

  showMistake(1);

  await screen.findByText(lead(SECOND));
  expect(screen.queryByText(TEXT)).toBeNull();
  expect(button().disabled).toBe(false);
  showMistake(0);
  await screen.findByText(TEXT);
  expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
  expect(callsTo(server, POST)).toHaveLength(1);
});

test("clears a failure when you move to another mistake", async () => {
  reviewBackend(available, {
    [POST]: () => failure(503, "service_unavailable"),
  });
  await openReview();
  click(BUTTON);
  await screen.findByRole("alert");

  showMistake(1);

  await screen.findByText(lead(SECOND));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("keeps the button pending when you leave the mistake and come back before the answer lands, and sends one request", async () => {
  let release: (() => void) | undefined;
  const server = reviewBackend(available, {
    [POST]: () =>
      new Promise((resolve) => {
        release = () => resolve(answered(TEXT)());
      }),
  });
  await openReview();
  click(BUTTON);
  await waitFor(() => expect(button().disabled).toBe(true));

  showMistake(1);
  await screen.findByText(lead(SECOND));
  expect(button().disabled).toBe(false);
  expect(button().getAttribute("aria-busy")).toBeNull();
  showMistake(0);

  await screen.findByText(lead(FIRST));
  expect(button().disabled).toBe(true);
  expect(button().getAttribute("aria-busy")).toBe("true");
  expect(document.querySelectorAll("[aria-busy]")).toHaveLength(1);
  click(BUTTON);
  expect(callsTo(server, POST)).toHaveLength(1);
  release?.();

  await screen.findByText(TEXT);
  expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
  expect(callsTo(server, POST)).toHaveLength(1);
});

test("writes an answer that lands while you are on another mistake to the move that was asked for", async () => {
  let release: (() => void) | undefined;
  const server = reviewBackend(available, {
    [POST]: () =>
      new Promise((resolve) => {
        release = () => resolve(answered(TEXT)());
      }),
  });
  await openReview();
  click(BUTTON);
  await waitFor(() => expect(button().disabled).toBe(true));
  showMistake(1);
  await screen.findByText(lead(SECOND));

  release?.();
  await waitFor(() => expect(callsTo(server, POST)).toHaveLength(1));
  showMistake(0);

  await screen.findByText(TEXT);
  expect(screen.queryByRole("button", { name: BUTTON })).toBeNull();
});

test("refuses an answer that names another move, shows the general message, and writes nothing", async () => {
  reviewBackend(available, {
    [POST]: answered(TEXT, "llm", null, SECOND.half_move),
  });
  await openReview();

  click(BUTTON);

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(generalMessage);
  expect(screen.queryByText(TEXT)).toBeNull();
  expect(button().disabled).toBe(false);
  showMistake(1);
  await screen.findByText(lead(SECOND));
  expect(screen.queryByText(TEXT)).toBeNull();
  expect(button().disabled).toBe(false);
});
