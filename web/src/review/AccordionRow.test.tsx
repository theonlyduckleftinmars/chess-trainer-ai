import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { prefersReducedMotion } from "@/test/reviewServer";
import { AccordionRow } from "./AccordionRow";

function row(open: boolean) {
  return (
    <ul>
      <AccordionRow
        label="Blunder"
        move="11. Ng5"
        swing="54% → 23%"
        open={open}
        onToggle={() => undefined}
      >
        Better was Ng3.
      </AccordionRow>
    </ul>
  );
}

test("an opened row's body is shown even when Motion never loads", () => {
  prefersReducedMotion(false);
  const view = render(row(false));

  view.rerender(row(true));

  const body = screen.getByText("Better was Ng3.").closest("[role='region']");
  expect(body).not.toBeNull();
  expect((body as HTMLElement).style.height).not.toBe("0px");
  expect((body as HTMLElement).style.opacity).not.toBe("0");
});
