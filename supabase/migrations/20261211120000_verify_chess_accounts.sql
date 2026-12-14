alter table public.chess_accounts add column verified_at timestamptz;

revoke insert on public.chess_accounts from authenticated;
grant insert (user_id, site, username) on public.chess_accounts to authenticated;

create unique index chess_accounts_verified_owner_idx
  on public.chess_accounts (site, username)
  where verified_at is not null;

create function private.verify_chess_account(site text, username text)
returns boolean
language sql
security definer
set search_path = ''
as $$
  with marked as (
    update public.chess_accounts a
    set verified_at = pg_catalog.now()
    where a.user_id = (select auth.uid())
      and a.site = $1
      and a.username = $2
    returning a.id
  )
  select exists (select 1 from marked);
$$;

revoke execute on function private.verify_chess_account(text, text)
  from public, anon, service_role;
grant execute on function private.verify_chess_account(text, text) to authenticated;

create or replace function sched.due_auto_syncs(max_rows integer)
returns table (user_id uuid, site text)
language sql
stable
security definer
set search_path = ''
as $$
  select a.user_id, a.site
  from public.chess_accounts a
  where a.auto_sync_until > pg_catalog.now()
    and (a.site <> 'lichess' or a.verified_at is not null)
    and not exists (
      select 1 from public.sync_jobs j
      where j.user_id = a.user_id
        and j.site = a.site
        and j.created_at > pg_catalog.now() - interval '23 hours'
    )
  order by a.last_synced_at nulls first, a.id
  limit greatest(0, least(coalesce(max_rows, 0), 50));
$$;
