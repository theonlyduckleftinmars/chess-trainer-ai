import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Table, TableBody, TableCell, TableRow } from "./table";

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
