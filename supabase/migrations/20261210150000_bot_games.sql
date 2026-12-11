create table public.bot_games (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  site text not null check (site in ('chesscom', 'lichess')),
  time_class text not null
    check (time_class in ('bullet', 'blitz', 'rapid', 'classical', 'correspondence')),
  model text not null check (model in ('blitz', 'rapid')),
  your_color text not null check (your_color in ('white', 'black')),
  your_source text not null check (your_source in ('rating', 'shadow')),
  your_rating integer not null check (your_rating between 100 and 3500),
  goal_rating integer not null check (goal_rating between 100 and 3500),
  seed bigint not null check (seed >= 0),
  status text not null check (status in ('queued', 'running', 'done', 'failed')),
  error_code text check (error_code ~ '^[a-z0-9_]{1,64}$'),
  moves text
    constraint bot_games_moves_format check (
      moves ~ '^[a-h][1-8][a-h][1-8][qrbn]?( [a-h][1-8][a-h][1-8][qrbn]?)*$'
    )
    constraint bot_games_moves_count check (
      char_length(moves) - char_length(replace(moves, ' ', '')) < 300
    ),
  result text check (result in ('white', 'black', 'draw')),
  ending text check (
    ending in (
      'checkmate', 'stalemate', 'repetition', 'fifty_moves', 'insufficient_material',
      'move_cap'
    )
  ),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint bot_games_played_together check (
    (moves is null) = (result is null) and (moves is null) = (ending is null)
  ),
  constraint bot_games_done_has_moves check ((status = 'done') = (moves is not null))
);

create unique index bot_games_one_active_per_user_idx
  on public.bot_games (user_id) where status in ('queued', 'running');
create index bot_games_user_created_at_idx
  on public.bot_games (user_id, created_at desc, id desc);

alter table public.bot_games enable row level security;

grant select, insert, delete on public.bot_games to authenticated;
grant update (status, error_code, moves, result, ending, updated_at)
  on public.bot_games to authenticated;

create policy bot_games_select on public.bot_games
  for select to authenticated using ((select auth.uid()) = user_id);
create policy bot_games_insert on public.bot_games
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy bot_games_update on public.bot_games
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy bot_games_delete on public.bot_games
  for delete to authenticated using ((select auth.uid()) = user_id);
