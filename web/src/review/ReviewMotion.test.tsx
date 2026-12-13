import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { flagRows, openRows, PANEL, showMistake } from "@/test/reviewDom";
import {
  openReview,
  prefersReducedMotion,
  reviewBackend,
} from "@/test/reviewServer";

const regions = () =>
  screen
    .getByRole("region", { name: PANEL })
    .querySelectorAll("[role='region']");

test("with reduced motion a row's body is there while it is open and gone the moment it shuts", async () => {
  reviewBackend();
  await openReview();

  expect(regions()).toHaveLength(1);
  showMistake(1);

  expect(regions()).toHaveLength(1);
  expect(flagRows()[0].getAttribute("aria-expanded")).toBe("false");
  expect(flagRows()[1].getAttribute("aria-expanded")).toBe("true");
  showMistake(1);
  expect(regions()).toHaveLength(0);
});

test("an open row names its body with aria-controls, and the body is a region named by its row", async () => {
  reviewBackend();
  await openReview();

  const [row] = flagRows();
  const body = document.getElementById(row.getAttribute("aria-controls") ?? "");
  expect(body?.getAttribute("role")).toBe("region");
  expect(body?.getAttribute("aria-labelledby")).toBe(row.id);
});

test("with motion allowed the shut row's body is removed once it has faded out, and the next one is there", async () => {
  reviewBackend();
  await openReview();
  prefersReducedMotion(false);
  const first = flagRows()[0];
  expect(first.getAttribute("aria-expanded")).toBe("true");

  showMistake(1);

  expect(first.getAttribute("aria-expanded")).toBe("false");
  expect(openRows()).toHaveLength(1);
  await waitFor(() => expect(regions()).toHaveLength(1), { timeout: 3000 });
  expect(
    document.getElementById(flagRows()[1].getAttribute("aria-controls") ?? ""),
  ).not.toBeNull();
});
