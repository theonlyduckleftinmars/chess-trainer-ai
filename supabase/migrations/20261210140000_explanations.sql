create table public.explanations (
  game_id uuid not null,
  half_move smallint not null check (half_move between 1 and 600),
  user_id uuid not null references auth.users (id) on delete cascade,
  facts_sha256 text not null check (facts_sha256 ~ '^[0-9a-f]{64}$'),
  text text not null check (char_length(text) between 1 and 400),
  provider text not null check (char_length(provider) between 1 and 40),
  model text not null check (char_length(model) between 1 and 100),
  prompt_version smallint not null check (prompt_version > 0),
  created_at timestamptz not null default now(),
  primary key (game_id, half_move),
  foreign key (game_id, user_id)
    references public.games (id, user_id) on delete cascade
);

create index explanations_user_id_idx on public.explanations (user_id);

alter table public.explanations enable row level security;

grant select, insert, delete on public.explanations to authenticated;

create policy explanations_select on public.explanations
  for select to authenticated using ((select auth.uid()) = user_id);
create policy explanations_insert on public.explanations
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy explanations_delete on public.explanations
  for delete to authenticated using ((select auth.uid()) = user_id);
