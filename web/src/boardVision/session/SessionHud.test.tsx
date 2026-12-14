import { render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { INTRO, missedFeedback, rightFeedback } from "./feedback";
import { SessionHud } from "./SessionHud";

function hud(
  props: Partial<Parameters<typeof SessionHud>[0]> = {},
  children?: string,
) {
  return render(
    <SessionHud
      label="Find"
      at={6}
      total={20}
      feedback={INTRO}
      say="Find d8, 7 of 20."
      {...props}
    >
      {children}
    </SessionHud>,
  );
}

test("the HUD shows the label, the prompt count and a segment for each prompt", () => {
  hud({}, "d8");

  const card = screen.getByRole("region", { name: "This session" });
  expect(within(card).getByText("Find")).toBeDefined();
  expect(within(card).getByText("d8")).toBeDefined();
  expect(within(card).getByText("Prompt")).toBeDefined();
  expect(within(card).getByText("7 of 20")).toBeDefined();
  const segments = [
    ...screen.getByTestId("segments").querySelectorAll("[data-state]"),
  ].map((segment) => segment.getAttribute("data-state"));
  expect(segments).toHaveLength(20);
  expect(segments.slice(0, 6)).toEqual(Array(6).fill("done"));
  expect(segments[6]).toBe("current");
  expect(segments.slice(7)).toEqual(Array(13).fill("ahead"));
});

test("the count never runs past the last prompt", () => {
  hud({ at: 20 });

  expect(screen.getByText("20 of 20")).toBeDefined();
});

test("the segments are hidden from a screen reader, which hears the count and the live region", () => {
  hud();

  expect(screen.getByTestId("segments").getAttribute("aria-hidden")).toBe(
    "true",
  );
  expect(screen.getByRole("status").textContent).toBe("Find d8, 7 of 20.");
});

test("the status line is hidden from a screen reader, since the live region says the same", () => {
  hud({ feedback: missedFeedback("c4", true) });

  const line = screen.getByText(/Missed\. That was/).closest("p");
  expect(line?.getAttribute("aria-hidden")).toBe("true");
  expect(line?.textContent).toBe(
    "Missed. That was c4. It comes back in a moment.",
  );
  expect(within(line!).getByText("c4").tagName).toBe("B");
});

test("a right answer shows a check mark, and a miss or the first line does not", () => {
  const { rerender } = hud({
    feedback: rightFeedback(900, "learning", "learning", "c4"),
  });
  expect(document.querySelector("p[aria-hidden='true'] svg")).not.toBeNull();

  rerender(
    <SessionHud
      label="Find"
      at={6}
      total={20}
      feedback={missedFeedback("c4", false)}
      say=""
    />,
  );
  expect(document.querySelector("p[aria-hidden='true'] svg")).toBeNull();

  rerender(
    <SessionHud label="Find" at={0} total={20} feedback={INTRO} say="" />,
  );
  expect(document.querySelector("p[aria-hidden='true'] svg")).toBeNull();
  expect(
    screen.getByText(
      "Answer at your pace. Quick answers, about 3 seconds, count toward mastery.",
    ),
  ).toBeDefined();
});

test("no clock is shown anywhere in the HUD", () => {
  hud();

  expect(document.body.textContent).not.toMatch(/\d:\d\d|seconds? left|timer/i);
});
