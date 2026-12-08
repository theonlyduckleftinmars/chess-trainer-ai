import type { QueryClient } from "@tanstack/react-query";
import { auth } from "./client";

export async function isSignedIn() {
  const { data } = await auth.getSession();
  return data.session !== null;
}

export function clearCacheOnUserChange(queryClient: QueryClient) {
  let userId: string | undefined;
  auth.onAuthStateChange((_event, session) => {
    if (session?.user.id !== userId) {
      userId = session?.user.id;
      queryClient.clear();
    }
  });
}
