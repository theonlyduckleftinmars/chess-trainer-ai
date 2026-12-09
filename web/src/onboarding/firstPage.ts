import type { QueryClient } from "@tanstack/react-query";
import { accountsQuery, goalsQuery } from "@/lib/endpoints";

function setupOf(queryClient: QueryClient) {
  return Promise.all([
    queryClient.fetchQuery(accountsQuery),
    queryClient.fetchQuery(goalsQuery),
  ]);
}

export async function firstPageFor(queryClient: QueryClient) {
  try {
    const [accounts, goals] = await setupOf(queryClient);
    return accounts.length === 0 && goals.length === 0 ? "/welcome" : "/games";
  } catch {
    return "/games";
  }
}

export async function hasAccountAndGoal(queryClient: QueryClient) {
  try {
    const [accounts, goals] = await setupOf(queryClient);
    return accounts.length > 0 && goals.length > 0;
  } catch {
    return false;
  }
}
