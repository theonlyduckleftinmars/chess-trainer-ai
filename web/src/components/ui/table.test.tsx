import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "./table";

test("a table is a region named by the heading it points to", () => {
  render(
    <>
      <h2 id="openings">As White</h2>
      <Table aria-labelledby="openings">
        <TableBody>
          <TableRow>
            <TableCell>Sicilian Defense</TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </>,
  );

  expect(screen.getByRole("region", { name: "As White" })).toBeDefined();
});

test("a table without a label does not compile", () => {
  const unnamed = (
    // @ts-expect-error a table must say which heading names it
    <Table>
      <TableBody />
    </Table>
  );

  expect(unnamed).toBeDefined();
});

test("a table is 12 px below 360 px and 14 px from there, and no head is condensed", () => {
  render(
    <Table aria-labelledby="t">
      <TableHeader>
        <TableRow>
          <TableHead>Games</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        <TableRow>
          <TableCell>10</TableCell>
        </TableRow>
      </TableBody>
    </Table>,
  );

  const classes = screen.getByRole("table").className;
  expect(classes).toContain("text-xs");
  expect(classes).toContain("min-[360px]:text-sm");
  const head = screen.getByRole("columnheader").className;
  expect(head).not.toContain("font-stretch");
  expect(head).not.toMatch(/(?:max-md|max-sm):text-/);
});
