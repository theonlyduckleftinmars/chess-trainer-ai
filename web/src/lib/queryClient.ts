import { QueryClient } from "@tanstack/react-query";
import type { ApiError } from "./api";

declare module "@tanstack/react-query" {
  interface Register {
    defaultError: ApiError;
  }
}

export function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}
