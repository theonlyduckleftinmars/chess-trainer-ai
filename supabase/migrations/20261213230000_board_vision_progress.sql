create table public.board_vision_progress (
  user_id uuid not null references auth.users (id) on delete cascade,
  skill text not null check (skill in ('find', 'name', 'move')),
  side text not null check (side in ('white', 'black')),
  item text not null,
  state text not null check (state in ('learning', 'known', 'mastered')),
  run smallint not null check (run between 0 and 3),
  run_days smallint not null check (run_days between 0 and 3),
  last_day date,
  due_on date not null,
  updated_at timestamptz not null default now(),
  primary key (user_id, skill, side, item),
  constraint board_vision_progress_item_for_skill check (
    (skill in ('find', 'name') and item ~ '^[a-h][1-8]$')
    or (
      skill = 'move' and side = 'white'
      and item in ('pawn', 'piece', 'capture', 'castle', 'check')
    )
  ),
  constraint board_vision_progress_run_days_within_run check (run_days <= run),
  constraint board_vision_progress_last_day_with_run
    check ((last_day is null) = (run = 0)),
  constraint board_vision_progress_state_matches_run check (
    (state = 'learning' and run < 3)
    or (state = 'known' and run = 3 and run_days = 1)
    or (state = 'mastered' and run = 3 and run_days >= 2)
  )
);

alter table public.board_vision_progress enable row level security;

grant select, insert on public.board_vision_progress to authenticated;
grant update (state, run, run_days, last_day, due_on, updated_at)
  on public.board_vision_progress to authenticated;

create policy board_vision_progress_select on public.board_vision_progress
  for select to authenticated using ((select auth.uid()) = user_id);
create policy board_vision_progress_insert on public.board_vision_progress
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy board_vision_progress_update on public.board_vision_progress
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
