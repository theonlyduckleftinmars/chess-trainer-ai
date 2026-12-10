import type { Matcher } from "@testing-library/dom";

export const lineText =
  (text: string | RegExp): Matcher =>
  (_own, element) => {
    const all = element?.textContent ?? "";
    return (
      element?.tagName === "P" &&
      (typeof text === "string" ? all === text : text.test(all))
    );
  };
