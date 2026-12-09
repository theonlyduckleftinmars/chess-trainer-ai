import { isRunning, type Sync } from "@/lib/endpoints";
import { unit } from "./describe";

const REVIEWS_PER_SYNC = 10;

function skipped(sync: Sync) {
  return sync.skipped_count > 0
    ? ` ${sync.skipped_count} skipped: no rating, not standard chess, not finished, or not readable.`
    : "";
}

function reviewing(imported: number) {
  const count = Math.min(imported, REVIEWS_PER_SYNC);
  return count === 1
    ? " The newest game is being reviewed."
    : ` The newest ${count} are being reviewed.`;
}

export function syncText(sync: Sync, someReviewing: boolean) {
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
  const queued = someReviewing ? reviewing(sync.imported_count) : "";
  return `Imported ${newest}.${queued}${skipped(sync)}`;
}

export function syncAnnouncement(sync: Sync | null | undefined, ended: number) {
  if (isRunning(sync)) return "Importing your games.";
  if (ended > 0 && sync?.status === "done") {
    return `Import finished: ${unit(sync.imported_count, "game")} imported.`;
  }
  return "";
}
