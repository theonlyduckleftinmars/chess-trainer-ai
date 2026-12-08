create schema private;
grant usage on schema private to authenticated;

create function private.delete_my_account()
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from auth.users where id = (select auth.uid());
end;
$$;

grant execute on function private.delete_my_account() to authenticated;
