-- Run only on a separate monitoring project. Vercel uses a server-only secret API key.
create table if not exists public.monitor_windows (
    observed_at timestamptz primary key,
    mean_ms double precision not null,
    p95_ms double precision not null,
    error_pct double precision not null check (error_pct between 0 and 100),
    requests_per_s double precision not null,
    score double precision not null,
    threshold double precision not null,
    unusual boolean not null,
    kind text not null check (kind in ('normal','latency','errors'))
);
alter table public.monitor_windows enable row level security;
revoke all on public.monitor_windows from public, anon, authenticated;
grant select,insert,delete on public.monitor_windows to service_role;

create or replace function public.store_windows(batch jsonb) returns void
language plpgsql security invoker set search_path='' as $$
begin
    if jsonb_array_length(batch) > 100 then raise exception 'Batch too large'; end if;
    insert into public.monitor_windows
    select to_timestamp(w."timestamp"/1000.0),w.mean_ms,w.p95_ms,w.error_pct,
        w.requests_per_s,w.score,w.threshold,w.unusual,w.kind
    from jsonb_to_recordset(batch) as w("timestamp" bigint,mean_ms float8,
        p95_ms float8,error_pct float8,requests_per_s float8,score float8,
        threshold float8,unusual boolean,kind text)
    on conflict (observed_at) do nothing;
    delete from public.monitor_windows where observed_at < now() - interval '7 days';
end;
$$;
revoke all on function public.store_windows(jsonb) from public, anon, authenticated;
grant execute on function public.store_windows(jsonb) to service_role;
