-- Samvaad AI: search only chosen documents. Run after 001 and 002.
-- Safe to run again. If you re-run 001 or 002, run this file again afterwards.

drop function if exists public.match_chunks(extensions.vector, uuid, integer);

create or replace function public.match_chunks(
    query_embedding extensions.vector(768),
    match_owner_id uuid,
    match_count integer default 4,
    filter_document_ids uuid[] default null  -- null means all documents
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
    with mine as materialized (
        select c.document_id, d.filename, c.page, c.chunk_index, c.content,
               c.embedding
        from document_chunks c
        join documents d on d.id = c.document_id
        where d.owner_id = match_owner_id
          and (filter_document_ids is null or d.id = any (filter_document_ids))
    )
    select document_id, filename, page, chunk_index, content,
           1 - (embedding <=> query_embedding) as similarity
    from mine
    order by embedding <=> query_embedding
    limit least(greatest(match_count, 1), 20);
$$;

revoke execute on function
    public.match_chunks(extensions.vector, uuid, integer, uuid[])
    from public, anon;
grant execute on function
    public.match_chunks(extensions.vector, uuid, integer, uuid[])
    to authenticated, service_role;

notify pgrst, 'reload schema';
