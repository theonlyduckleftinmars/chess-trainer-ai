import { useMutation } from "@tanstack/react-query";
import { useCallback, useRef } from "react";
import { currentUserId } from "@/auth/session";
import { ApiError, UNAUTHORIZED } from "./api";

export function useUserMutation<Variables, Data>({
  mutationKey,
  mutationFn,
  onSuccess,
  onSettled,
}: {
  mutationKey?: readonly unknown[];
  mutationFn: (variables: Variables, owner: string) => Promise<Data>;
  onSuccess?: (data: Data, variables: Variables) => unknown;
  onSettled?: () => unknown;
}) {
  const running = useRef(false);
  const { mutate, ...mutation } = useMutation<Data, ApiError, Variables>({
    mutationKey,
    // a mutation paused offline would start later, maybe with someone else shown
    networkMode: "always",
    mutationFn: async (variables) => {
      const owner = currentUserId();
      const shown = () => currentUserId() === owner;
      try {
        if (typeof owner !== "string") throw new ApiError(UNAUTHORIZED);
        try {
          const data = await mutationFn(variables, owner);
          if (shown()) await onSuccess?.(data, variables);
          return data;
        } finally {
          if (shown()) await onSettled?.();
        }
      } finally {
        running.current = false;
      }
    },
  });
  const start = useCallback(
    (variables: Variables) => {
      // a second click lands before the first one shows as pending
      if (running.current) return;
      running.current = true;
      mutate(variables);
    },
    [mutate],
  );
  return { ...mutation, mutate: start };
}
