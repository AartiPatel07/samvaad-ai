-- Samvaad AI, Phase 8: rate limits. Run after 001, 002 and 003.
-- Safe to run again. Re-running keeps limits you have changed.

create table if not exists public.rate_limit_rules (
    action         text not null,
    scope          text not null check (scope in ('user', 'everyone')),
    window_seconds integer not null check (window_seconds > 0),
    max_hits       integer not null check (max_hits >= 0),
    primary key (action, scope, window_seconds)
);

insert into public.rate_limit_rules (action, scope, window_seconds, max_hits)
values
    ('ask',    'user',     60,    10),
    ('ask',    'user',     86400, 100),
    ('ask',    'everyone', 86400, 400),
    ('upload', 'user',     3600,  10),
    ('upload', 'everyone', 86400, 100)
on conflict do nothing;

create table if not exists public.rate_limit_counters (
    subject        uuid not null,  -- the user, or all zeros for "everyone"
    action         text not null,
    window_seconds integer not null,
    window_start   timestamptz not null,
    hits           integer not null,
    primary key (subject, action, window_seconds)
);

-- Nobody reads or writes these tables directly. Only the function below does.
alter table public.rate_limit_rules enable row level security;
alter table public.rate_limit_counters enable row level security;
revoke all on public.rate_limit_rules, public.rate_limit_counters
    from anon, authenticated;

-- Count one use of an action for the signed-in user.
-- Returns 0 if allowed, otherwise the seconds to wait. The limits live in the
-- database, so a caller cannot choose them.
create or replace function public.consume_rate_limit(p_action text)
returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
    caller uuid := auth.uid();
    wait_seconds integer;
begin
    if caller is null then
        raise exception 'not signed in' using errcode = '42501';
    end if;
    if not exists (
        select 1 from public.rate_limit_rules r where r.action = p_action
    ) then
        raise exception 'unknown action';
    end if;

    -- One request at a time per action, so two cannot both take the last slot.
    perform pg_advisory_xact_lock(hashtext('rate:' || p_action));

    select max(ceil(extract(epoch from
               c.window_start + make_interval(secs => r.window_seconds) - now()
           )))::integer
      into wait_seconds
      from public.rate_limit_rules r
      join public.rate_limit_counters c
        on c.action = r.action
       and c.window_seconds = r.window_seconds
       and c.subject = case r.scope when 'user' then caller
                       else '00000000-0000-0000-0000-000000000000'::uuid end
     where r.action = p_action
       and c.window_start + make_interval(secs => r.window_seconds) > now()
       and c.hits >= r.max_hits;

    if wait_seconds is not null then
        return greatest(wait_seconds, 1);
    end if;

    insert into public.rate_limit_counters as c
        (subject, action, window_seconds, window_start, hits)
    select case r.scope when 'user' then caller
           else '00000000-0000-0000-0000-000000000000'::uuid end,
           r.action, r.window_seconds, now(), 1
      from public.rate_limit_rules r
     where r.action = p_action
    on conflict (subject, action, window_seconds) do update
       set hits = case
               when c.window_start + make_interval(secs => c.window_seconds) > now()
               then c.hits + 1 else 1 end,
           window_start = case
               when c.window_start + make_interval(secs => c.window_seconds) > now()
               then c.window_start else now() end;
    return 0;
end;
$$;

revoke execute on function public.consume_rate_limit(text) from public, anon;
grant execute on function public.consume_rate_limit(text) to authenticated;

notify pgrst, 'reload schema';
