import type { Matcher } from "@testing-library/dom";

export function readText(node: Element) {
  const copy = node.cloneNode(true) as Element;
  for (const hidden of copy.querySelectorAll("[aria-hidden='true']")) {
    hidden.remove();
  }
  return copy.textContent ?? "";
}

export const lineText =
  (text: string | RegExp): Matcher =>
  (_own, element) => {
    const all = element ? readText(element) : "";
    return (
      element?.tagName === "P" &&
      (typeof text === "string" ? all === text : text.test(all))
    );
  };
