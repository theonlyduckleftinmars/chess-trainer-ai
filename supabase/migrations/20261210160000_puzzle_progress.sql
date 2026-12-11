create table public.puzzle_progress (
  game_id uuid not null,
  half_move smallint not null check (half_move between 1 and 600),
  user_id uuid not null references auth.users (id) on delete cascade,
  step smallint not null check (step between 0 and 4),
  due_at timestamptz not null,
  last_result text not null check (last_result in ('clean', 'helped', 'missed')),
  updated_at timestamptz not null default now(),
  primary key (game_id, half_move),
  foreign key (game_id, user_id)
    references public.games (id, user_id) on delete cascade
);

create index puzzle_progress_user_due_idx on public.puzzle_progress (user_id, due_at);

alter table public.puzzle_progress enable row level security;

grant select, insert on public.puzzle_progress to authenticated;
grant update (step, due_at, last_result, updated_at)
  on public.puzzle_progress to authenticated;

create policy puzzle_progress_select on public.puzzle_progress
  for select to authenticated using ((select auth.uid()) = user_id);
create policy puzzle_progress_insert on public.puzzle_progress
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy puzzle_progress_update on public.puzzle_progress
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
