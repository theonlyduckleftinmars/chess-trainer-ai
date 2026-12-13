import { screen, within } from "@testing-library/react";
import { readText } from "./lineText";

export const goalItems = (label: "Goal" | "Goals" = "Goal") =>
  within(screen.getByRole("list", { name: label }))
    .getAllByRole("listitem")
    .map((item) => item.textContent);

export const reviewGoals = () =>
  within(screen.getByRole("list", { name: "Review goals" }))
    .getAllByRole("listitem")
    .map(readText);

export const accountLines = () =>
  within(
    screen.getByRole("region", { name: "Linked chess accounts" }),
  ).getAllByRole("listitem");
