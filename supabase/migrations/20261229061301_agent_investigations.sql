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
alter publication supabase_realtime add table public.agent_investigations;
