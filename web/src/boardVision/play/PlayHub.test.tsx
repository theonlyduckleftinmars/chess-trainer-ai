import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import {
  allMastered,
  progressWith,
  showProgress,
  today,
} from "@/test/boardVisionProgress";
import { clock, square } from "@/test/boardVisionSession";
import { renderAt, session } from "@/test/helpers";
import { KINDS, kindOf, type Progress } from "../mastery";
import { LINES } from "./lines";

const sans = new Set(LINES.flatMap((line) => line.moves.map(({ san }) => san)));

function atPlay(play: Progress["steps"]["play"] = {}) {
  return progressWith({
    fw: allMastered("fw"),
    nw: allMastered("nw"),
    fb: allMastered("fb"),
    nb: allMastered("nb"),
    play,
  });
}

const kindRow = (label: string) =>
  within(screen.getByRole("list", { name: "Kinds of move" }))
    .getByText(label)
    .closest("li")!;

test("every example the hub lists for a kind of move is a move in the lines, of that kind", async () => {
  await renderAt("/board-vision", session);
  showProgress(atPlay());
  await screen.findByRole("list", { name: "Kinds of move" });

  for (const { id, label } of KINDS) {
    const examples = kindRow(label).querySelector(".font-mono")!.textContent!;
    for (const san of examples.split(", ")) {
      expect(sans, san).toContain(san);
      expect(kindOf(san), san).toBe(id);
    }
  }
});

test("what the session writes is what the hub shows when you go back", async () => {
  vi.spyOn(Math, "random").mockReturnValue(0);
  clock();
  await renderAt("/board-vision", session);
  showProgress(
    atPlay({
      pawn: {
        state: "learning",
        run: 2,
        runDays: 1,
        lastDay: today() - 1,
        due: today(),
      },
    }),
  );
  fireEvent.click(await screen.findByRole("link", { name: "Start session" }));
  await screen.findByRole("group", { name: /^Board seen from/ });

  fireEvent.click(square("e2"));
  fireEvent.click(square("e4"));
  fireEvent.click(screen.getByRole("link", { name: "Board vision" }));

  await waitFor(() => {
    expect(kindRow("Pawn moves").textContent).toContain("Mastered");
  });
  expect(kindRow("Piece moves").textContent).toContain("New");
  vi.restoreAllMocks();
});
