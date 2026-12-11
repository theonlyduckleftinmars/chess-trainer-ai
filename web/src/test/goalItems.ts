import { screen, within } from "@testing-library/react";

export const goalItems = (label: "Goal" | "Goals" = "Goal") =>
  within(screen.getByRole("list", { name: label }))
    .getAllByRole("listitem")
    .map((item) => item.textContent);
