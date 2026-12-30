-- Samvaad AI, Phase 3 schema. Run this once in the Supabase SQL Editor.
-- It is safe to run again.

create schema if not exists extensions;
create extension if not exists vector with schema extensions;

create table if not exists public.documents (
    id           uuid primary key default gen_random_uuid(),
    owner_id     uuid not null,
    filename     text not null,
    content_hash text not null,
    created_at   timestamptz not null default now(),
    unique (owner_id, content_hash)
);

create table if not exists public.document_chunks (
    id          bigint generated always as identity primary key,
    document_id uuid not null references public.documents (id) on delete cascade,
    chunk_index integer not null,
    page        integer not null,
    content     text not null,
    embedding   extensions.vector(768) not null,
    unique (document_id, chunk_index)
);

create index if not exists document_chunks_embedding_idx
    on public.document_chunks
    using hnsw (embedding extensions.vector_cosine_ops);

-- Row Level Security with no policies: browser keys can read nothing.
alter table public.documents enable row level security;
alter table public.document_chunks enable row level security;

revoke all on public.documents, public.document_chunks from anon, authenticated;
grant select, insert, update, delete
    on public.documents, public.document_chunks to service_role;

-- Save a document and all its chunks in one transaction.
create or replace function public.save_document(
    p_owner_id uuid,
    p_filename text,
    p_content_hash text,
    p_chunks jsonb
)
returns table (document_id uuid, created boolean)
language plpgsql
set search_path = public, extensions
as $$
#variable_conflict use_column
declare
    new_id uuid;
begin
    insert into documents (owner_id, filename, content_hash)
    values (p_owner_id, p_filename, p_content_hash)
    on conflict (owner_id, content_hash) do nothing
    returning id into new_id;

    if new_id is null then
        return query
            select d.id, false from documents d
            where d.owner_id = p_owner_id and d.content_hash = p_content_hash;
        return;
    end if;

    insert into document_chunks (document_id, chunk_index, page, content, embedding)
    select new_id,
           (item ->> 'chunk_index')::integer,
           (item ->> 'page')::integer,
           item ->> 'content',
           (item ->> 'embedding')::vector
    from jsonb_array_elements(p_chunks) as item;

    return query select new_id, true;
end;
$$;

-- Return the chunks of one owner that are closest to the query vector.
create or replace function public.match_chunks(
    query_embedding extensions.vector(768),
    match_owner_id uuid,
    match_count integer default 4
)
returns table (
    document_id uuid,
    filename text,
    page integer,
    chunk_index integer,
    content text,
    similarity double precision
)
language sql
stable
set search_path = public, extensions
as $$
    select c.document_id,
           d.filename,
           c.page,
           c.chunk_index,
           c.content,
           1 - (c.embedding <=> query_embedding) as similarity
    from document_chunks c
    join documents d on d.id = c.document_id
    where d.owner_id = match_owner_id
    order by c.embedding <=> query_embedding
    limit least(greatest(match_count, 1), 20);
$$;

revoke execute on function public.save_document(uuid, text, text, jsonb)
    from public, anon, authenticated;
revoke execute on function
    public.match_chunks(extensions.vector, uuid, integer)
    from public, anon, authenticated;
grant execute on function public.save_document(uuid, text, text, jsonb)
    to service_role;
grant execute on function
    public.match_chunks(extensions.vector, uuid, integer)
    to service_role;

-- Tell the Data API to reload the schema.
notify pgrst, 'reload schema';
