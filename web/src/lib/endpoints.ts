import { queryOptions } from "@tanstack/react-query";
import { z } from "zod";
import { request } from "./api";
import { polling } from "./polling";
import { sites, timeClasses, type Site, type TimeClass } from "./vocab";

const accountSchema = z.object({
  site: z.enum(sites),
  username: z.string(),
});

const goalSchema = z.object({
  site: z.enum(sites),
  time_class: z.enum(timeClasses),
  current_rating: z.number().int(),
  goal_rating: z.number().int(),
});

const syncSchema = z.object({
  id: z.uuid(),
  site: z.enum(sites),
  status: z.enum(["queued", "running", "done", "failed"]),
  imported_count: z.number().int(),
  skipped_count: z.number().int(),
  error_code: z.string().nullable(),
});

const exportSchema = z.record(
  z.string(),
  z.array(z.record(z.string(), z.unknown())),
);

export type Account = z.infer<typeof accountSchema>;
export type Goal = z.infer<typeof goalSchema>;
export type Sync = z.infer<typeof syncSchema>;

export const accountsQuery = queryOptions({
  queryKey: ["chess-accounts"],
  queryFn: () => request("GET", "/chess-accounts", z.array(accountSchema)),
});

export const goalsQuery = queryOptions({
  queryKey: ["goals"],
  queryFn: () => request("GET", "/goals", z.array(goalSchema)),
});

export function isRunning(sync: Sync | null | undefined) {
  return sync?.status === "queued" || sync?.status === "running";
}

export const latestSyncQuery = queryOptions({
  queryKey: ["syncs", "latest"],
  queryFn: () => request("GET", "/syncs/latest", syncSchema.nullable()),
  ...polling(isRunning),
});

export const linkAccount = (site: Site, username: string) =>
  request("PUT", `/chess-accounts/${site}`, accountSchema, { username });

export const unlinkAccount = (site: Site) =>
  request("DELETE", `/chess-accounts/${site}`, z.null());

export const saveGoal = (goal: Goal) =>
  request("PUT", `/goals/${goal.site}/${goal.time_class}`, goalSchema, {
    current_rating: goal.current_rating,
    goal_rating: goal.goal_rating,
  });

export const removeGoal = (site: Site, timeClass: TimeClass) =>
  request("DELETE", `/goals/${site}/${timeClass}`, z.null());

export const startSync = (site: Site) =>
  request("POST", "/syncs", syncSchema, { site });

export const exportData = () => request("GET", "/account/export", exportSchema);

export const deleteAccount = () => request("DELETE", "/account", z.null());
