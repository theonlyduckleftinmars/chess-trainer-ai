alter table public.chess_accounts add column auto_sync_until timestamptz;

grant update (auto_sync_until) on public.chess_accounts to authenticated;

create schema sched;

revoke all on schema sched from public, anon, authenticated, service_role;
grant usage on schema sched to app_api;

-- The one exception to "nothing lists users": only app_api may run it, with no role set
create function sched.due_auto_syncs(max_rows integer)
returns table (user_id uuid, site text)
language sql
stable
security definer
set search_path = ''
as $$
  select a.user_id, a.site
  from public.chess_accounts a
  where a.auto_sync_until > pg_catalog.now()
    and not exists (
      select 1 from public.sync_jobs j
      where j.user_id = a.user_id
        and j.site = a.site
        and j.created_at > pg_catalog.now() - interval '23 hours'
    )
  order by a.last_synced_at nulls first, a.id
  limit greatest(0, least(coalesce(max_rows, 0), 50));
$$;

revoke execute on function sched.due_auto_syncs(integer)
  from public, anon, authenticated, service_role;
grant execute on function sched.due_auto_syncs(integer) to app_api;
