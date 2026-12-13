import { fireEvent, screen, within } from "@testing-library/react";

export const FIRST_MISTAKE =
  "After move 4: your opponent played h6. Your next move, Nd5, was an inaccuracy.";

export function board() {
  return screen.getByRole("img", { name: /^Chess board\./ });
}

export function boardLabel() {
  return board().getAttribute("aria-label");
}

export function pieceOn(square: string) {
  return (
    document
      .querySelector(`[data-piece][id$="-${square}"]`)
      ?.getAttribute("data-piece") ?? null
  );
}

export function markedSquares() {
  return [...document.querySelectorAll<HTMLElement>("[data-square]")]
    .filter((square) => square.querySelector<HTMLElement>("[style*=last-move]"))
    .map((square) => square.dataset.square);
}

export function arrowSquares() {
  return [...document.querySelectorAll("marker")].map((marker) =>
    marker.id.replace(/^chessboard-arrowhead-\d+-/, ""),
  );
}

export function humanLine() {
  return screen.queryByText(
    (_, node) =>
      node?.tagName === "P" &&
      !!node.textContent?.startsWith("Players near your goal"),
  );
}

export function panel() {
  return within(screen.getByRole("region", { name: /^Your mistakes/ }));
}

export function currentMove() {
  return document.querySelector("[aria-current=true]")?.textContent ?? null;
}

export function announcements() {
  return screen
    .getAllByRole("status")
    .filter((node) => !node.id.startsWith("DndLiveRegion"))
    .map((node) => node.textContent)
    .filter(Boolean);
}

export function press(key: string, init: KeyboardEventInit = {}) {
  fireEvent.keyDown(document.body, { key, ...init });
}
