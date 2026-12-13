import { useEffect } from "react";

function inFormField(target: EventTarget | null) {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable ||
      target.closest("input, textarea, select, [data-accordion]") !== null)
  );
}

export function useArrowKeys(onPrevious: () => void, onNext: () => void) {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
        return;
      }
      if (inFormField(event.target)) return;
      if (event.key === "ArrowLeft") onPrevious();
      else if (event.key === "ArrowRight") onNext();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onPrevious, onNext]);
}
