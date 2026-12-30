create table public.agent_investigations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  created_at timestamptz not null default now(),
  namespace text not null default 'All namespaces',
  stage smallint not null default 0 check (stage between 0 and 6),
  status text not null default 'running' check (status in ('running','complete','partial','failed','no_ai')),
  root_cause text,
  confidence smallint check (confidence between 0 and 100),
  diagnosis jsonb
);
create index agent_runs_by_user on public.agent_investigations(user_id, created_at desc);
alter table public.agent_investigations enable row level security;
revoke all on public.agent_investigations from anon, authenticated;
grant select, insert(id), update(stage, status, root_cause, confidence, diagnosis)
  on public.agent_investigations to authenticated;
create policy own_runs on public.agent_investigations for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- Create the investigations:% channel pattern in InsForge Realtime first.
alter table realtime.channels enable row level security;
create policy own_investigation_channel on realtime.channels for select to authenticated
  using (realtime.channel_name() = 'investigations:' || (select auth.uid())::text);

-- Send only a refresh signal, never diagnosis or evidence. Reads still require RLS.
create function public.notify_investigation() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform realtime.publish('investigations:' || new.user_id::text,
                           'investigation_changed', jsonb_build_object('id', new.id));
  return new;
end;
$$;
revoke all on function public.notify_investigation() from public;
create trigger investigation_changed after insert or update on public.agent_investigations
  for each row execute function public.notify_investigation();
