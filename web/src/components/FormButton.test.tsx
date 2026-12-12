import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { FormButton } from "./FormButton";

function button() {
  return screen.getByRole("button") as HTMLButtonElement;
}

test("a button that is not busy has no spinner and no busy state", () => {
  render(<FormButton>Save</FormButton>);

  expect(button().getAttribute("aria-busy")).toBeNull();
  expect(button().disabled).toBe(false);
  expect(button().querySelector("svg")).toBeNull();
});

test("a busy button is disabled, says so in words, and shows a spinner that is hidden from screen readers", () => {
  render(
    <FormButton busy busyLabel="Saving...">
      Save
    </FormButton>,
  );

  expect(button().textContent).toBe("Saving...");
  expect(button().disabled).toBe(true);
  expect(button().getAttribute("aria-busy")).toBe("true");
  const spinner = button().querySelector("svg");
  expect(spinner?.getAttribute("aria-hidden")).toBe("true");
  expect(button().querySelector("[role='status']")).toBeNull();
  expect(spinner?.getAttribute("class")).toContain(
    "motion-reduce:animate-none",
  );
});

test("a busy button without a busy label keeps its words", () => {
  render(<FormButton busy>Confirm my email</FormButton>);

  expect(button().textContent).toBe("Confirm my email");
  expect(button().disabled).toBe(true);
});

test("a disabled button that is not busy shows no spinner", () => {
  render(<FormButton disabled>Save</FormButton>);

  expect(button().disabled).toBe(true);
  expect(button().getAttribute("aria-busy")).toBeNull();
  expect(button().querySelector("svg")).toBeNull();
});

test("every button is at least 44 pixels tall, and the variants keep their look", () => {
  render(
    <>
      <FormButton>Primary</FormButton>
      <FormButton variant="outline">Quiet</FormButton>
    </>,
  );

  for (const name of ["Primary", "Quiet"]) {
    expect(screen.getByRole("button", { name }).className).toContain(
      "min-h-11",
    );
  }
  expect(screen.getByRole("button", { name: "Primary" }).className).toContain(
    "bg-cobalt",
  );
  expect(screen.getByRole("button", { name: "Quiet" }).className).toContain(
    "underline",
  );
});
