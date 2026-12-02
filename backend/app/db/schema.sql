create extension if not exists pgcrypto;

create table if not exists public.sessions (
    id uuid primary key default gen_random_uuid(),
    mode text not null check (mode in ('gemini', 'mock')),
    started_at timestamptz not null default now(),
    ended_at timestamptz
);

create table if not exists public.transcript_turns (
    id uuid primary key default gen_random_uuid(),
    session_id uuid not null references public.sessions(id) on delete cascade,
    role text not null check (role in ('user', 'assistant')),
    content text not null,
    created_at timestamptz not null default now()
);

create index if not exists transcript_turns_session_created_idx
    on public.transcript_turns (session_id, created_at);

alter table public.sessions enable row level security;
alter table public.transcript_turns enable row level security;
