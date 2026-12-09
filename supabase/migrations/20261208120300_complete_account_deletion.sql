create function private.discard_auth_log_row()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  return null;
end;
$$;

-- Auth's log rows hold the user's ID and email and nothing reads them, so they are never stored
create trigger discard_auth_log_rows
before insert on auth.audit_log_entries
for each row execute function private.discard_auth_log_row();

create or replace function private.delete_my_account()
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from auth.users where id = (select auth.uid());
  delete from auth.flow_state
  where user_id = (select auth.uid()) or linking_target_id = (select auth.uid());
end;
$$;
