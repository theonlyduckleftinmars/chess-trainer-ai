import { skipToken, useQuery, useQueryClient } from "@tanstack/react-query";

const utcDay = () => new Date().toISOString().slice(0, 10);

export function useDayLimit(key: readonly [string]) {
  const queryClient = useQueryClient();
  const { data } = useQuery<string>({
    queryKey: key,
    queryFn: skipToken,
    gcTime: Infinity,
  });

  return {
    reached: data === utcDay(),
    reach: () => queryClient.setQueryData(key, utcDay()),
  };
}
