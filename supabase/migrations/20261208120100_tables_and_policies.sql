create table public.chess_accounts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  site text not null check (site in ('chesscom', 'lichess')),
  username text not null check (username ~ '^[a-z0-9_-]{2,30}$'),
  last_synced_at timestamptz,
  unique (user_id, site)
);

alter table public.chess_accounts enable row level security;

grant select, insert, delete on public.chess_accounts to authenticated;
grant update (last_synced_at) on public.chess_accounts to authenticated;

create policy chess_accounts_select on public.chess_accounts
  for select to authenticated using ((select auth.uid()) = user_id);
create policy chess_accounts_insert on public.chess_accounts
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy chess_accounts_update on public.chess_accounts
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy chess_accounts_delete on public.chess_accounts
  for delete to authenticated using ((select auth.uid()) = user_id);


create table public.rating_goals (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  site text not null check (site in ('chesscom', 'lichess')),
  time_class text not null
    check (time_class in ('bullet', 'blitz', 'rapid', 'classical', 'correspondence')),
  current_rating integer not null check (current_rating between 100 and 3500),
  goal_rating integer not null check (goal_rating between 100 and 3500),
  unique (user_id, site, time_class)
);

alter table public.rating_goals enable row level security;

grant select, insert, delete on public.rating_goals to authenticated;
grant update (current_rating, goal_rating) on public.rating_goals to authenticated;

create policy rating_goals_select on public.rating_goals
  for select to authenticated using ((select auth.uid()) = user_id);
create policy rating_goals_insert on public.rating_goals
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy rating_goals_update on public.rating_goals
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy rating_goals_delete on public.rating_goals
  for delete to authenticated using ((select auth.uid()) = user_id);


create table public.games (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  site text not null check (site in ('chesscom', 'lichess')),
  external_id text not null check (external_id ~ '^[A-Za-z0-9_-]{1,64}$'),
  played_at timestamptz not null,
  time_class text not null
    check (time_class in ('bullet', 'blitz', 'rapid', 'classical', 'correspondence')),
  user_color text not null check (user_color in ('white', 'black')),
  result text not null check (result in ('win', 'loss', 'draw')),
  user_rating integer not null check (user_rating between 100 and 3500),
  opponent_rating integer not null check (opponent_rating between 100 and 3500),
  moves text not null
    constraint games_moves_format check (
      moves ~ '^[a-h][1-8][a-h][1-8][qrbn]?( [a-h][1-8][a-h][1-8][qrbn]?)*$'
    )
    constraint games_moves_count check (
      char_length(moves) - char_length(replace(moves, ' ', '')) < 600
    ),
  analysis_status text not null default 'none'
    check (analysis_status in ('none', 'queued', 'running', 'done', 'failed')),
  analysis_started_at timestamptz,
  analysis_error text check (analysis_error ~ '^[a-z0-9_]{1,64}$'),
  unique (user_id, site, external_id),
  unique (id, user_id),
  foreign key (user_id, site)
    references public.chess_accounts (user_id, site) on delete cascade
);

create index games_user_played_at_idx on public.games (user_id, played_at desc, id desc);

alter table public.games enable row level security;

grant select, insert, delete on public.games to authenticated;
grant update (analysis_status, analysis_started_at, analysis_error)
  on public.games to authenticated;

create policy games_select on public.games
  for select to authenticated using ((select auth.uid()) = user_id);
create policy games_insert on public.games
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy games_update on public.games
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy games_delete on public.games
  for delete to authenticated using ((select auth.uid()) = user_id);


create table public.analyses (
  game_id uuid primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  engine text not null check (char_length(engine) between 1 and 64),
  node_limit integer not null check (node_limit > 0),
  evals jsonb not null check (
    case
      when jsonb_typeof(evals) = 'array' then jsonb_array_length(evals) between 1 and 601
      else false
    end
  ),
  created_at timestamptz not null default now(),
  foreign key (game_id, user_id)
    references public.games (id, user_id) on delete cascade
);

create index analyses_user_id_idx on public.analyses (user_id);

alter table public.analyses enable row level security;

grant select, insert, delete on public.analyses to authenticated;

create policy analyses_select on public.analyses
  for select to authenticated using ((select auth.uid()) = user_id);
create policy analyses_insert on public.analyses
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy analyses_delete on public.analyses
  for delete to authenticated using ((select auth.uid()) = user_id);


create table public.sync_jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  site text not null check (site in ('chesscom', 'lichess')),
  status text not null check (status in ('queued', 'running', 'done', 'failed')),
  imported_count integer not null default 0 check (imported_count >= 0),
  skipped_count integer not null default 0 check (skipped_count >= 0),
  error_code text check (error_code ~ '^[a-z0-9_]{1,64}$'),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index sync_jobs_one_active_per_user_idx
  on public.sync_jobs (user_id) where status in ('queued', 'running');
create index sync_jobs_user_created_at_idx on public.sync_jobs (user_id, created_at desc);

alter table public.sync_jobs enable row level security;

grant select, insert on public.sync_jobs to authenticated;
grant update (status, imported_count, skipped_count, error_code, updated_at)
  on public.sync_jobs to authenticated;

create policy sync_jobs_select on public.sync_jobs
  for select to authenticated using ((select auth.uid()) = user_id);
create policy sync_jobs_insert on public.sync_jobs
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy sync_jobs_update on public.sync_jobs
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
