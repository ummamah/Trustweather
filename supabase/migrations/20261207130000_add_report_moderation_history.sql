alter table public.incident_reports
    add column verification_status text not null default 'unverified'
        check (verification_status in ('unverified', 'pending_review', 'verified', 'rejected')),
    add column moderation_note text,
    add column verification_source_url text,
    add column verification_source_timestamp timestamptz,
    add constraint verified_report_requires_current_source
        check (
            verification_status <> 'verified'
            or (
                verification_source_url like 'https://%'
                and verification_source_timestamp is not null
            )
        );

create table public.incident_report_history (
    id uuid primary key default gen_random_uuid(),
    report_id uuid not null references public.incident_reports(id) on delete cascade,
    verification_status text not null
        check (verification_status in ('unverified', 'pending_review', 'verified', 'rejected')),
    note text,
    source_url text,
    source_timestamp timestamptz,
    changed_by uuid references auth.users(id) on delete set null,
    changed_at timestamptz not null default now()
);

create index incident_report_history_report_idx
    on public.incident_report_history (report_id, changed_at);

alter table public.incident_report_history enable row level security;
grant select on public.incident_report_history to authenticated;
revoke insert, update, delete on public.incident_report_history from anon, authenticated;

create policy "Report owners and administrators can read report history"
    on public.incident_report_history
    for select
    to authenticated
    using (
        exists (
            select 1
            from public.incident_reports as report
            where report.id = incident_report_history.report_id
                and report.reporter_id = (select auth.uid())
        )
        or (select auth.jwt() -> 'app_metadata' ->> 'role') = 'admin'
    );

grant update on public.incident_reports to authenticated;

create policy "Administrators can review reports"
    on public.incident_reports
    for update
    to authenticated
    using ((select auth.jwt() -> 'app_metadata' ->> 'role') = 'admin')
    with check ((select auth.jwt() -> 'app_metadata' ->> 'role') = 'admin');

create policy "Administrators can read reports"
    on public.incident_reports
    for select
    to authenticated
    using ((select auth.jwt() -> 'app_metadata' ->> 'role') = 'admin');

create or replace function public.validate_incident_report_verification()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
    source_host text;
begin
    if new.verification_status = 'verified' then
        source_host := lower(substring(new.verification_source_url from '^https://([^/:?#]+)'));
        if source_host is null
            or not (source_host = 'gov.in' or source_host like '%.gov.in')
            or new.verification_source_timestamp is null
            or new.verification_source_timestamp < now() - interval '24 hours'
            or new.verification_source_timestamp > now() + interval '5 minutes' then
            raise exception 'Verified reports require a current HTTPS government source and timestamp';
        end if;
    end if;
    return new;
end;
$$;

create trigger incident_report_verification_before_change
    before insert or update of verification_status, verification_source_url,
        verification_source_timestamp
    on public.incident_reports
    for each row
    execute function public.validate_incident_report_verification();

revoke all on function public.validate_incident_report_verification() from public, anon, authenticated;

create or replace function public.record_incident_report_history()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    if tg_op = 'INSERT' then
        insert into public.incident_report_history (
            report_id, verification_status, note, source_url, source_timestamp, changed_by
        ) values (
            new.id, new.verification_status, new.moderation_note,
            new.verification_source_url, new.verification_source_timestamp, auth.uid()
        );
    elsif old.verification_status is distinct from new.verification_status
        or old.moderation_note is distinct from new.moderation_note
        or old.verification_source_url is distinct from new.verification_source_url
        or old.verification_source_timestamp is distinct from new.verification_source_timestamp then
        insert into public.incident_report_history (
            report_id, verification_status, note, source_url, source_timestamp, changed_by
        ) values (
            new.id, new.verification_status, new.moderation_note,
            new.verification_source_url, new.verification_source_timestamp, auth.uid()
        );
    end if;
    return new;
end;
$$;

create trigger incident_report_history_after_change
    after insert or update of verification_status, moderation_note,
        verification_source_url, verification_source_timestamp
    on public.incident_reports
    for each row
    execute function public.record_incident_report_history();

revoke all on function public.record_incident_report_history() from public, anon, authenticated;
