alter table public.games
  add column opening_eco text check (opening_eco ~ '^[A-E][0-9]{2}$'),
  add column opening_name text check (char_length(opening_name) between 1 and 120),
  add column book_exit_ply smallint check (book_exit_ply between 1 and 600),
  add column book_exit_by text check (book_exit_by in ('user', 'opponent')),
  add constraint games_book_exit_by_needs_ply
    check (book_exit_by is null or book_exit_ply is not null);

grant update (opening_eco, opening_name, book_exit_ply, book_exit_by)
  on public.games to authenticated;
