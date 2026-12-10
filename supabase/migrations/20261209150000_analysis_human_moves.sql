alter table public.analyses
  add column human_moves jsonb check (
    human_moves is null or case
      when jsonb_typeof(human_moves) = 'array' then jsonb_array_length(human_moves) <= 300
      else false
    end
  );
