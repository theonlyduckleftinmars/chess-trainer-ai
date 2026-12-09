import { isRunning, type Sync } from "@/lib/endpoints";
import { unit } from "./describe";

function skipped(sync: Sync) {
  return sync.skipped_count > 0
    ? ` ${sync.skipped_count} skipped: no rating or not standard chess.`
    : "";
}

function reviewing(count: number) {
  return count === 1
    ? " 1 game is being reviewed."
    : ` ${count} games are being reviewed.`;
}

export function syncText(sync: Sync, reviewingCount: number) {
  if (sync.status === "queued") return "Waiting to start.";
  if (sync.status === "running") {
    return `Importing... ${unit(sync.imported_count, "game")} so far.${skipped(sync)}`;
  }
  if (sync.imported_count === 0) {
    return `No new rated standard games found. Play one, then press Sync.${skipped(sync)}`;
  }
  const newest =
    sync.imported_count === 1
      ? "your newest game"
      : `your newest ${sync.imported_count} games`;
  const queued = reviewingCount > 0 ? reviewing(reviewingCount) : "";
  return `Imported ${newest}.${queued}${skipped(sync)}`;
}

export function syncAnnouncement(sync: Sync | null | undefined, ended: number) {
  if (isRunning(sync)) return "Importing your games.";
  if (ended > 0 && sync?.status === "done") {
    return `Import finished: ${unit(sync.imported_count, "game")} imported.`;
  }
  return "";
}
