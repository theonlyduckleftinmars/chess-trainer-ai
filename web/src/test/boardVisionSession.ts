import { fireEvent, screen } from "@testing-library/react";
import { afterEach, vi } from "vitest";

export const NAME_LABEL = "The square's name: its letter, then its number";

const original = window.matchMedia;

afterEach(() => {
  window.matchMedia = original;
});

export function pickOnly() {
  window.matchMedia = (query) =>
    ({
      matches: query.includes("pointer: coarse"),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }) as unknown as MediaQueryList;
}

export function clock() {
  const time = { now: 0 };
  vi.spyOn(performance, "now").mockImplementation(() => time.now);
  return time;
}

export function square(name: string) {
  const found = document.querySelector<HTMLElement>(`[data-square="${name}"]`);
  if (!found) throw new Error(`no square ${name}`);
  return found;
}

export const asked = () => screen.getByTestId("prompt").textContent ?? "";

export const marked = () =>
  document.querySelector<HTMLElement>("[data-mark='target']")?.dataset.square ??
  "";

export const other = (name: string) => (name === "a1" ? "h8" : "a1");

export function find(name: string) {
  fireEvent.click(square(name));
}

export function typeName(name: string) {
  const input = screen.getByLabelText(NAME_LABEL);
  fireEvent.change(input, { target: { value: name[0] } });
  fireEvent.change(input, { target: { value: name } });
}

export const status = () => screen.getByRole("status").textContent ?? "";

export const feedback = () =>
  document.querySelector("section[aria-label='This session'] p[aria-hidden]")
    ?.textContent ?? "";
