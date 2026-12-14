import { MutationObserver, type QueryClient } from "@tanstack/react-query";
import { currentUserId } from "@/auth/session";
import { ApiError, NETWORK_ERROR, UNAUTHORIZED } from "@/lib/api";
import { saveBoardVisionAnswers, type SavedBoardVision } from "@/lib/endpoints";
import { applyAnswer, dayNumber, itemsOf, type Progress } from "./mastery";
import {
  answersBody,
  PROGRESS_KEY,
  progressFromSaved,
  type Entry,
} from "./saved";

export const UNSAVED_KEY = ["board-vision", "unsaved"] as const;
export const SAVE_KEY = ["board-vision", "save"] as const;
export const BATCH_SIZE = 10;
export const MAX_MS = 600_000;
export const MAX_RETRIES = 5;
const RETRY_FIRST_MS = 2000;
const RETRY_LAST_MS = 20_000;
const TOO_MANY = 429;
const SERVER_ERROR = 500;

export type Batch = {
  readonly id: number;
  readonly owner: string | null | undefined;
  readonly day: number;
  readonly session: number;
  readonly entries: readonly Entry[];
  readonly sent: boolean;
};

let lastId = 0;
let lastSession = 0;

export const newSession = () => (lastSession += 1);

export function retryable(error: ApiError) {
  if (error.status === undefined) return error.code === NETWORK_ERROR;
  return error.status >= SERVER_ERROR || error.status === TOO_MANY;
}

export const retryDelay = (failures: number) =>
  Math.min(RETRY_FIRST_MS * 2 ** failures, RETRY_LAST_MS);

export function withUnsaved(
  saved: Progress,
  batches: readonly Batch[],
): Progress {
  return batches.reduce(
    (progress, batch) =>
      batch.entries.reduce(
        (inner, { step, item, ok, ms }) =>
          applyAnswer(inner, step, item, ok, ms, batch.day),
        progress,
      ),
    saved,
  );
}

const unsavedOf = (client: QueryClient) =>
  client.getQueryData<readonly Batch[]>(UNSAVED_KEY) ?? [];

function dropBatch(client: QueryClient, id: number) {
  client.setQueryData<readonly Batch[]>(UNSAVED_KEY, (batches = []) =>
    batches.filter((batch) => batch.id !== id),
  );
}

function send(client: QueryClient, batch: Batch) {
  const stillShown = () => currentUserId() === batch.owner;
  const observer = new MutationObserver<SavedBoardVision, ApiError, Batch>(
    client,
    {
      mutationKey: SAVE_KEY,
      meta: { session: batch.session },
      scope: { id: SAVE_KEY.join("/") },
      networkMode: "always",
      retry: (failures, error) => failures < MAX_RETRIES && retryable(error),
      retryDelay,
      mutationFn: ({ owner, entries, day }) => {
        if (typeof owner !== "string") throw new ApiError(UNAUTHORIZED);
        return saveBoardVisionAnswers(answersBody(entries, day), owner);
      },
      onSuccess: async (saved) => {
        await client.cancelQueries({ queryKey: PROGRESS_KEY });
        if (!stillShown()) return;
        client.setQueryData(
          PROGRESS_KEY,
          progressFromSaved(saved, dayNumber(new Date())),
        );
        dropBatch(client, batch.id);
      },
      onError: () => {
        if (!stillShown()) return;
        dropBatch(client, batch.id);
        void client.invalidateQueries({ queryKey: PROGRESS_KEY });
      },
    },
  );
  observer
    .mutate(batch)
    .catch(() => undefined)
    .finally(() => observer.reset());
}

export function flushUnsaved(client: QueryClient) {
  const open = unsavedOf(client).find((batch) => !batch.sent);
  if (!open) return;
  const sent = { ...open, sent: true };
  client.setQueryData<readonly Batch[]>(UNSAVED_KEY, (batches = []) =>
    batches.map((batch) => (batch.id === open.id ? sent : batch)),
  );
  send(client, sent);
}

export function currentProgress(client: QueryClient) {
  const saved = client.getQueryData<Progress>(PROGRESS_KEY);
  return saved && withUnsaved(saved, unsavedOf(client));
}

export function recordAnswer(
  client: QueryClient,
  entry: Entry,
  day: number,
  session: number,
) {
  if (!itemsOf(entry.step).includes(entry.item)) {
    throw new RangeError(`no item ${entry.item} in ${entry.step}`);
  }
  const owner = currentUserId();
  const open = unsavedOf(client).find((batch) => !batch.sent);
  if (
    open &&
    (open.day !== day || open.owner !== owner || open.session !== session)
  ) {
    flushUnsaved(client);
  }
  const ms = Math.min(MAX_MS, Math.max(0, Math.round(entry.ms)));
  const added = { ...entry, ms };
  client.setQueryData<readonly Batch[]>(UNSAVED_KEY, (batches = []) => {
    const last = batches.at(-1);
    if (last && !last.sent) {
      return [
        ...batches.slice(0, -1),
        { ...last, entries: [...last.entries, added] },
      ];
    }
    return [
      ...batches,
      {
        id: (lastId += 1),
        owner,
        day,
        session,
        entries: [added],
        sent: false,
      },
    ];
  });
  if (unsavedOf(client).at(-1)!.entries.length >= BATCH_SIZE) {
    flushUnsaved(client);
  }
}
