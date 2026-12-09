import type { Query } from "@tanstack/react-query";

export const POLL_MS = 3000;

export function polling<T>(isActive: (data: T | undefined) => boolean) {
  return {
    refetchInterval: (query: Query<T>) =>
      query.state.status !== "error" && isActive(query.state.data)
        ? POLL_MS
        : false,
    retry: 2,
    retryDelay: POLL_MS,
  };
}
