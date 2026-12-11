create table public.account_ratings (
  user_id uuid not null references auth.users (id) on delete cascade,
  site text not null check (site in ('chesscom', 'lichess')),
  time_class text not null
    check (time_class in ('bullet', 'blitz', 'rapid', 'classical', 'correspondence')),
  rating integer not null check (rating between 100 and 3500),
  provisional boolean not null default false,
  updated_at timestamptz not null default now(),
  primary key (user_id, site, time_class),
  foreign key (user_id, site)
    references public.chess_accounts (user_id, site) on delete cascade
);

alter table public.account_ratings enable row level security;

grant select, insert on public.account_ratings to authenticated;
grant update (rating, provisional, updated_at)
  on public.account_ratings to authenticated;

create policy account_ratings_select on public.account_ratings
  for select to authenticated using ((select auth.uid()) = user_id);
create policy account_ratings_insert on public.account_ratings
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy account_ratings_update on public.account_ratings
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
