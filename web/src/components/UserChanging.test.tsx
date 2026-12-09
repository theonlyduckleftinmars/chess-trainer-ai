import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { UserChanging } from "./UserChanging";

test("shows that the page is loading and reloads it on request", () => {
  const reload = vi.fn();
  vi.stubGlobal("location", { ...window.location, reload });
  render(<UserChanging />);

  expect(screen.getByRole("status").textContent).toBe("Loading...");
  fireEvent.click(screen.getByRole("button", { name: "Reload the page" }));

  expect(reload).toHaveBeenCalledTimes(1);
});
