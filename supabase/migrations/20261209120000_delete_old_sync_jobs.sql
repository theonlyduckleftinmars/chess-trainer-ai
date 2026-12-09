grant delete on public.sync_jobs to authenticated;

create policy sync_jobs_delete on public.sync_jobs
  for delete to authenticated using ((select auth.uid()) = user_id);
