import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Card, CardInset } from "./Card";
import { mono, Mono } from "./Mono";

test("a card is flat: a hairline border, a ground step and a 20 px radius, with no shadow and no hover lift", () => {
  render(<Card>Review goals</Card>);

  const classes = screen.getByText("Review goals").className;
  expect(classes).toContain("border-card-border");
  expect(classes).toContain("bg-paper");
  expect(classes).toContain("rounded-lg");
  expect(classes).not.toMatch(/shadow|hover:|translate|transition/);
});

test("a card is a div unless it is told to be a section", () => {
  const { rerender } = render(<Card>One</Card>);
  expect(screen.getByText("One").tagName).toBe("DIV");

  rerender(
    <Card as="section" aria-label="Goals">
      One
    </Card>,
  );
  expect(screen.getByRole("region", { name: "Goals" }).tagName).toBe("SECTION");
});

test("a card takes the classes it is given and keeps its own", () => {
  render(<Card className="p-0">Games</Card>);

  const classes = screen.getByText("Games").className;
  expect(classes).toContain("p-0");
  expect(classes).not.toContain("p-6");
  expect(classes).toContain("border-card-border");
});

test("an inset is the one box a card holds: a ground fill with an 8 px radius and no border of its own", () => {
  render(
    <Card>
      <CardInset>Your winning chance</CardInset>
    </Card>,
  );

  const classes = screen.getByText("Your winning chance").className;
  expect(classes).toContain("bg-ground");
  expect(classes).toContain("rounded-sm");
  expect(classes).not.toMatch(/border|shadow/);
});

test("mono numbers are JetBrains Mono with tabular figures", () => {
  render(<Mono>1512</Mono>);

  expect(mono).toContain("font-mono");
  expect(mono).toContain("tabular-nums");
  expect(screen.getByText("1512").className).toContain("tabular-nums");
});
