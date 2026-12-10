import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { ErrorLine } from "./ErrorLine";

test("an error line is one alert whose words are the message, with a shape that screen readers skip", () => {
  render(<ErrorLine>Wrong email or password.</ErrorLine>);

  const alert = screen.getByRole("alert");
  expect(screen.getAllByRole("alert")).toHaveLength(1);
  expect(alert.textContent).toBe("Wrong email or password.");
  expect(alert.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
});
