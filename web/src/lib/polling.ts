export const POLL_MS = 3000;
export const RATINGS_LAND_MS = 5000;

type Polled<T> = { state: { status: string; data: T | undefined } };

export function polling<T>(isActive: (data: T | undefined) => boolean) {
  return {
    refetchInterval: (query: Polled<T>) =>
      query.state.status !== "error" && isActive(query.state.data)
        ? POLL_MS
        : false,
    retry: 2,
    retryDelay: POLL_MS,
  };
}
