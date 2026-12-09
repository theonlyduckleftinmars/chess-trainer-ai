export const POLL_MS = 3000;
const MINUTE_MS = 60_000;
const POLLS_PER_MINUTE = MINUTE_MS / POLL_MS;

// One poll of a list reads every page, in order. The wait grows with the
// pages so a list costs no more reads than one page polled every 3 seconds,
// and it divides a minute so no 60 second window catches an extra poll.
export function listPollMs(pages: number) {
  const polls = Math.max(1, Math.floor(POLLS_PER_MINUTE / pages));
  return Math.max(POLL_MS * pages, MINUTE_MS / polls);
}

type Polled<T> = { state: { status: string; data: T | undefined } };

export function polling<T>(
  isActive: (data: T | undefined) => boolean,
  every: (data: T | undefined) => number = () => POLL_MS,
) {
  return {
    refetchInterval: (query: Polled<T>) =>
      query.state.status !== "error" && isActive(query.state.data)
        ? every(query.state.data)
        : false,
    retry: 2,
    retryDelay: POLL_MS,
  };
}
