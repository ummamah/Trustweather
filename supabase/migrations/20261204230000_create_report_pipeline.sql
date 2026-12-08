create extension if not exists postgis with schema extensions;

create table public.incident_reports (
    id uuid primary key default gen_random_uuid(),
    reporter_id uuid not null references auth.users(id) on delete cascade,
    event_type text not null check (event_type in (
        'flood', 'cyclone', 'storm', 'landslide', 'fire', 'earthquake', 'other'
    )),
    description text not null check (
        char_length(btrim(description)) between 10 and 1000
    ),
    locality text not null check (char_length(btrim(locality)) between 1 and 120),
    latitude numeric(6, 3),
    longitude numeric(6, 3),
    observed_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    check (
        (latitude is null and longitude is null)
        or (
            latitude between -90 and 90
            and longitude between -180 and 180
        )
    )
);

create index incident_reports_recent_idx
    on public.incident_reports (event_type, created_at desc);
create index incident_reports_reporter_idx
    on public.incident_reports (reporter_id, created_at desc);

create table public.official_alerts (
    id text primary key,
    source_name text not null,
    source_url text not null,
    title text not null,
    message text not null,
    event_type text not null,
    locality text,
    latitude numeric(6, 3),
    longitude numeric(6, 3),
    issued_at timestamptz not null,
    expires_at timestamptz,
    created_at timestamptz not null default now(),
    check (
        (latitude is null and longitude is null)
        or (
            latitude between -90 and 90
            and longitude between -180 and 180
        )
    )
);

alter table public.incident_reports enable row level security;
alter table public.official_alerts enable row level security;

revoke all on public.incident_reports from anon, authenticated;
grant select, insert on public.incident_reports to authenticated;

create policy "Users can read their own reports"
    on public.incident_reports
    for select
    to authenticated
    using (reporter_id = (select auth.uid()));

create policy "Users can submit their own reports"
    on public.incident_reports
    for insert
    to authenticated
    with check (reporter_id = (select auth.uid()));

create or replace function public.stamp_incident_report()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
    request_user_id uuid := auth.uid();
begin
    if request_user_id is null or new.reporter_id is distinct from request_user_id then
        raise exception 'Report owner must match the authenticated user';
    end if;

    new.created_at := now();
    new.observed_at := coalesce(new.observed_at, new.created_at);
    if new.observed_at < new.created_at - interval '24 hours'
        or new.observed_at > new.created_at + interval '5 minutes' then
        raise exception 'Observation time must be within the last 24 hours';
    end if;

    return new;
end;
$$;

create trigger incident_reports_stamp_before_insert
    before insert on public.incident_reports
    for each row
    execute function public.stamp_incident_report();

revoke all on function public.stamp_incident_report() from public, anon, authenticated;

revoke all on public.official_alerts from anon, authenticated;
grant select on public.official_alerts to anon, authenticated;

create policy "Clients can read active official alerts"
    on public.official_alerts
    for select
    to anon, authenticated
    using (expires_at is null or expires_at > now());

create or replace function public.get_community_signals()
returns table (
    event_type text,
    latitude numeric,
    longitude numeric,
    distinct_reporters bigint,
    first_observed_at timestamptz,
    last_observed_at timestamptz,
    official_confirmation text
)
language plpgsql
security definer
set search_path = public, extensions
as $$
begin
    if (select auth.uid()) is null then
        raise exception 'Authentication is required';
    end if;

    return query
    with recent_reports as (
        select
            report.event_type,
            report.reporter_id,
            report.latitude,
            report.longitude,
            report.observed_at,
            st_transform(
                st_setsrid(
                    st_makepoint(report.longitude::double precision, report.latitude::double precision),
                    4326
                ),
                3857
            ) as projected_location
        from public.incident_reports as report
        where report.created_at >= now() - interval '30 minutes'
            and report.latitude is not null
            and report.longitude is not null
    ),
    clustered_reports as (
        select
            recent_reports.*,
            st_clusterdbscan(
                recent_reports.projected_location,
                eps := 1000,
                minpoints := 1
            ) over (partition by recent_reports.event_type) as cluster_id
        from recent_reports
    )
    select
        clustered_reports.event_type,
        round(avg(clustered_reports.latitude), 3),
        round(avg(clustered_reports.longitude), 3),
        count(distinct clustered_reports.reporter_id),
        min(clustered_reports.observed_at),
        max(clustered_reports.observed_at),
        'Community reports only; not confirmed by government sources'
    from clustered_reports
    group by clustered_reports.event_type, clustered_reports.cluster_id
    having count(distinct clustered_reports.reporter_id) >= 3;
end;
$$;

revoke all on function public.get_community_signals() from public, anon;
grant execute on function public.get_community_signals() to authenticated;
