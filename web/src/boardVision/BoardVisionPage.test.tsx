import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderAt, session } from "@/test/helpers";
import {
  allMastered,
  item,
  progressWith,
  showProgress,
  squares,
} from "@/test/boardVisionProgress";
import { checkLine } from "./MasteredCard";
import { STEP_IDS } from "./mastery";

const path = () => screen.getByRole("region", { name: "Your path" });
const stepRows = () => within(path()).getAllByRole("listitem");
const card = (name: string) => screen.getByRole("region", { name });

test("a new learner sees step 1, a map with every square new, and the way ahead locked", async () => {
  await renderAt("/board-vision", session);

  expect(
    screen.getByRole("heading", { level: 1, name: "Board vision" }),
  ).toBeDefined();
  expect(
    screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent),
  ).toEqual(["Find the square, White's side", "Your path"]);
  const current = card("Find the square, White's side");
  expect(within(current).getByText("Step 1 of 5")).toBeDefined();
  expect(current.textContent).toContain("0 of 64 squares mastered");
  expect(within(current).getByRole("img").getAttribute("aria-label")).toBe(
    "Mastery map, seen from White's side: 0 mastered, 0 known, 0 learning, 64 new.",
  );
  expect(
    within(within(current).getByRole("list", { name: "Key" }))
      .getAllByRole("listitem")
      .map((row) => row.textContent),
  ).toEqual(["New64", "Learning0", "Known0", "Mastered0"]);
  expect(
    within(current).getByText("Nothing due for review yet."),
  ).toBeDefined();
  expect(within(current).getByText("20 prompts. No clock.")).toBeDefined();
  expect(
    within(current)
      .getByRole("link", { name: "Start session" })
      .getAttribute("href"),
  ).toBe("/board-vision/session/fw");
  expect(
    screen.getByText(
      "Saving progress is coming soon. For now, progress lasts until you close the page.",
    ),
  ).toBeDefined();
});

test("the path lists five steps, the first current and the rest locked, with step numbers for a screen reader", async () => {
  await renderAt("/board-vision", session);

  const rows = stepRows();
  expect(rows).toHaveLength(5);
  expect(rows.map((row) => row.getAttribute("aria-current"))).toEqual([
    "step",
    null,
    null,
    null,
    null,
  ]);
  expect(rows[0]!.textContent).toContain("Step 1: Find the square");
  expect(rows[0]!.textContent).toContain("White's side. You are here.");
  expect(rows[0]!.textContent).toContain("0 of 64");
  expect(rows[1]!.textContent).toContain("White's side. Opens after step 1.");
  expect(rows[1]!.textContent).toContain("Locked");
  expect(rows[4]!.textContent).toContain(
    "Openings, by kind of move. Opens after step 4.",
  );
  expect(within(path()).getByText("0 of 5 mastered")).toBeDefined();
});

test("midway through step 1 the map, key, bar and due squares follow the progress", async () => {
  await renderAt("/board-vision", session);
  showProgress(
    progressWith({
      fw: squares({ mastered: 41, known: 9, learning: 8 }, ["a6", "b4"]),
    }),
  );

  const current = await screen.findByRole("region", {
    name: "Find the square, White's side",
  });
  expect(current.textContent).toContain("41 of 64 squares mastered");
  expect(within(current).getByRole("img").getAttribute("aria-label")).toBe(
    "Mastery map, seen from White's side: 41 mastered, 9 known, 8 learning, 6 new.",
  );
  expect(
    within(within(current).getByRole("list", { name: "Key" }))
      .getAllByRole("listitem")
      .map((row) => row.textContent),
  ).toEqual(["New6", "Learning8", "Known9", "Mastered41"]);
  expect(current.textContent).toContain("Due for review: 2 squares");
  expect(current.textContent).toContain("a6, b4");
  expect(within(path()).getByText("41 of 64")).toBeDefined();
});

test("one square due is named in the singular", async () => {
  await renderAt("/board-vision", session);
  showProgress(
    progressWith({ fw: squares({ mastered: 3, known: 2 }, ["a4"]) }),
  );

  expect(await screen.findByText("Due for review: 1 square")).toBeDefined();
});

test("with White's squares mastered the path moves on to Black's side, and the map turns round", async () => {
  await renderAt("/board-vision", session);
  showProgress(
    progressWith({
      fw: allMastered("fw"),
      nw: allMastered("nw"),
      fb: squares({ mastered: 12, known: 14, learning: 20 }),
    }),
  );

  const current = await screen.findByRole("region", {
    name: "Find the square, Black's side",
  });
  expect(within(current).getByText("Step 3 of 5")).toBeDefined();
  expect(within(current).getByRole("img").getAttribute("aria-label")).toContain(
    "seen from Black's side: 12 mastered, 14 known, 20 learning, 18 new",
  );
  expect(
    within(current)
      .getByRole("link", { name: "Start session" })
      .getAttribute("href"),
  ).toBe("/board-vision/session/fb");
  const rows = stepRows();
  expect(rows.map((row) => row.getAttribute("aria-current"))).toEqual([
    null,
    null,
    "step",
    null,
    null,
  ]);
  expect(rows[0]!.textContent).toContain("Mastered");
  expect(rows[1]!.textContent).toContain("Mastered");
  expect(rows[3]!.textContent).toContain("Opens after step 3.");
  expect(within(path()).getByText("2 of 5 mastered")).toBeDefined();
});

test("strict order: a later step mastered early does not open it", async () => {
  await renderAt("/board-vision", session);
  showProgress(progressWith({ nb: allMastered("nb") }));

  expect(
    await screen.findByRole("region", {
      name: "Find the square, White's side",
    }),
  ).toBeDefined();
  expect(stepRows()[3]!.textContent).toContain("Locked");
});

test("the play step lists the five kinds of move with their states, and counts moves not prompts", async () => {
  await renderAt("/board-vision", session);
  showProgress(
    progressWith({
      fw: allMastered("fw"),
      nw: allMastered("nw"),
      fb: allMastered("fb"),
      nb: allMastered("nb"),
      play: {
        pawn: item("mastered", 99999),
        piece: item("known", 0),
        capture: item("learning"),
      },
    }),
  );

  const current = await screen.findByRole("region", {
    name: "Play the move, openings",
  });
  expect(within(current).getByText("Step 5 of 5")).toBeDefined();
  expect(current.textContent).toContain("1 of 5 kinds mastered");
  const kinds = within(
    within(current).getByRole("list", { name: "Kinds of move" }),
  )
    .getAllByRole("listitem")
    .map((row) => row.textContent);
  expect(kinds[0]).toContain("Pawn moves");
  expect(kinds[0]).toContain("Mastered");
  expect(kinds[1]).toContain("Known");
  expect(kinds[2]).toContain("Learning");
  expect(kinds[3]).toContain("New");
  expect(current.textContent).toContain("Due for review: 1 kind");
  expect(current.textContent).toContain("Piece moves");
  expect(within(current).getByText("20 moves. No clock.")).toBeDefined();
  expect(within(current).queryByRole("img")).toBeNull();
  expect(
    within(current)
      .getByRole("link", { name: "Start session" })
      .getAttribute("href"),
  ).toBe("/board-vision/session/play");
});

test("when everything is mastered the hub shows the small mastered card and nothing else", async () => {
  await renderAt("/board-vision", session);
  showProgress(
    progressWith(
      Object.fromEntries(STEP_IDS.map((id) => [id, allMastered(id)])),
      21,
    ),
  );

  const done = await screen.findByRole("region", {
    name: "Board vision mastered",
  });
  expect(done.textContent).toContain(
    "All 64 squares from both sides, and every kind of opening move.",
  );
  expect(done.textContent).toContain("Next check in about 3 weeks.");
  expect(
    within(done)
      .getByRole("link", { name: "Practise anyway" })
      .getAttribute("href"),
  ).toBe("/board-vision/session/mix");
  expect(
    within(done).queryByRole("link", { name: "Start the check" }),
  ).toBeNull();
  expect(screen.queryByRole("region", { name: "Your path" })).toBeNull();
  expect(
    screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent),
  ).toEqual(["Board vision mastered"]);
});

test("when the check is due the mastered card leads with Start the check", async () => {
  await renderAt("/board-vision", session);
  showProgress(
    progressWith(
      Object.fromEntries(STEP_IDS.map((id) => [id, allMastered(id)])),
      0,
    ),
  );

  const done = await screen.findByRole("region", {
    name: "Board vision mastered",
  });
  expect(
    within(done)
      .getByRole("link", { name: "Start the check" })
      .getAttribute("href"),
  ).toBe("/board-vision/session/check");
  expect(
    within(done)
      .getByRole("link", { name: "Practise anyway" })
      .getAttribute("href"),
  ).toBe("/board-vision/session/mix");
  expect(done.textContent).toContain("Your 2-minute check is due.");
});

test("the hub keeps its progress in memory and writes nothing to storage", async () => {
  await renderAt("/board-vision", session);
  const stored = { ...localStorage };

  showProgress(progressWith({ fw: squares({ mastered: 5 }) }));
  await waitFor(() =>
    expect(card("Find the square, White's side").textContent).toContain(
      "5 of 64 squares mastered",
    ),
  );

  expect({ ...localStorage }).toEqual(stored);
  expect(sessionStorage.length).toBe(0);
});

test.each([
  [
    0,
    "Your 2-minute check is due. Any square you've forgotten goes back into practice.",
  ],
  [
    -3,
    "Your 2-minute check is due. Any square you've forgotten goes back into practice.",
  ],
  [
    1,
    "Next check in 1 day. It takes 2 minutes, and any square you've forgotten goes back into practice.",
  ],
  [
    9,
    "Next check in 9 days. It takes 2 minutes, and any square you've forgotten goes back into practice.",
  ],
  [
    14,
    "Next check in about 2 weeks. It takes 2 minutes, and any square you've forgotten goes back into practice.",
  ],
  [
    21,
    "Next check in about 3 weeks. It takes 2 minutes, and any square you've forgotten goes back into practice.",
  ],
])("the check line for %i days is %s", (days, line) => {
  expect(checkLine(days)).toBe(line);
});
