-- Only for a disposable empty PostgreSQL instance, never a Supabase project.
create role authenticated;
create role anon;
create schema auth;
create table auth.users (id uuid primary key);
create function auth.uid() returns uuid language sql as
$$select current_setting('test.owner')::uuid$$;
grant usage on schema auth to authenticated;
create publication supabase_realtime;
insert into auth.users values ('00000000-0000-4000-8000-000000000001'),('00000000-0000-4000-8000-000000000002');
