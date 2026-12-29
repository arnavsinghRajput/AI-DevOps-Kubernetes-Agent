set role authenticated;
set test.owner='00000000-0000-4000-8000-000000000001';
insert into public.agent_investigations(id) values (gen_random_uuid()) returning *;
update public.agent_investigations set stage=6, status='complete' returning *;
do $$begin assert (select count(*)=1 from public.agent_investigations where stage=6); end$$;
set test.owner='00000000-0000-4000-8000-000000000002';
do $$begin
  assert not exists(select from public.agent_investigations);
  update public.agent_investigations set stage=0;
  assert not found;
  assert not has_table_privilege('anon','public.agent_investigations','select');
end$$;
