import type { QueryClient } from "@tanstack/react-query";
import { accountsQuery, goalsQuery } from "@/lib/endpoints";

export async function firstPageFor(queryClient: QueryClient) {
  try {
    const [accounts, goals] = await Promise.all([
      queryClient.fetchQuery(accountsQuery),
      queryClient.fetchQuery(goalsQuery),
    ]);
    return accounts.length === 0 && goals.length === 0 ? "/welcome" : "/games";
  } catch {
    return "/games";
  }
}
