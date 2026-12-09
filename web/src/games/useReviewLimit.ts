import { skipToken, useQuery, useQueryClient } from "@tanstack/react-query";

const KEY = ["review-limit"] as const;

const utcDay = () => new Date().toISOString().slice(0, 10);

export function useReviewLimit() {
  const queryClient = useQueryClient();
  const { data } = useQuery<string>({
    queryKey: KEY,
    queryFn: skipToken,
    gcTime: Infinity,
  });

  return {
    reached: data === utcDay(),
    reach: () => queryClient.setQueryData(KEY, utcDay()),
  };
}
