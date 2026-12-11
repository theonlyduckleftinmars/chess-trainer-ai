import { useSyncExternalStore } from "react";

export const MOVE_LIST_KEY = "puzzle-move-list";
const ON = "on";
const OFF = "off";

const listeners = new Set<() => void>();
let unsaved: boolean | null = null;

function stored() {
  try {
    return localStorage.getItem(MOVE_LIST_KEY) === ON;
  } catch {
    return false;
  }
}

const read = () => unsaved ?? stored();

export function setMoveList(on: boolean) {
  try {
    localStorage.setItem(MOVE_LIST_KEY, on ? ON : OFF);
    unsaved = null;
  } catch {
    unsaved = on;
  }
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void) {
  const heard = (event: StorageEvent) => {
    if (event.key !== null && event.key !== MOVE_LIST_KEY) return;
    unsaved = null;
    notify();
  };
  listeners.add(notify);
  window.addEventListener("storage", heard);
  return () => {
    listeners.delete(notify);
    window.removeEventListener("storage", heard);
  };
}

export function useMoveList() {
  return [useSyncExternalStore(subscribe, read), setMoveList] as const;
}
