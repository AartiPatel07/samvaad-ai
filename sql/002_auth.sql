-- Samvaad AI, Phase 6: per-user security. Run after 001_schema.sql.
-- It is safe to run again. If you re-run 001, run this file again afterwards.

-- New documents must belong to a real user. NOT VALID leaves old test rows alone.
alter table public.documents
    drop constraint if exists documents_owner_fk;
alter table public.documents
    add constraint documents_owner_fk
    foreign key (owner_id) references auth.users (id) on delete cascade not valid;

-- Signed-in users may use the tables, but only the rows the policies allow.
grant select, insert, delete
    on public.documents, public.document_chunks to authenticated;

drop policy if exists documents_select_own on public.documents;
create policy documents_select_own on public.documents
    for select to authenticated
    using (owner_id = (select auth.uid()));

drop policy if exists documents_insert_own on public.documents;
create policy documents_insert_own on public.documents
    for insert to authenticated
    with check (owner_id = (select auth.uid()));

drop policy if exists documents_delete_own on public.documents;
create policy documents_delete_own on public.documents
    for delete to authenticated
    using (owner_id = (select auth.uid()));

drop policy if exists chunks_select_own on public.document_chunks;
create policy chunks_select_own on public.document_chunks
    for select to authenticated
    using (exists (
        select 1 from public.documents d
        where d.id = document_id and d.owner_id = (select auth.uid())
    ));

drop policy if exists chunks_insert_own on public.document_chunks;
create policy chunks_insert_own on public.document_chunks
    for insert to authenticated
    with check (exists (
        select 1 from public.documents d
        where d.id = document_id and d.owner_id = (select auth.uid())
    ));

-- Search only the owner's chunks. An index over everyone's chunks could return
-- too few rows after filtering, so this compares the owner's chunks exactly.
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
    with mine as materialized (
        select c.document_id, d.filename, c.page, c.chunk_index, c.content,
               c.embedding
        from document_chunks c
        join documents d on d.id = c.document_id
        where d.owner_id = match_owner_id
    )
    select document_id, filename, page, chunk_index, content,
           1 - (embedding <=> query_embedding) as similarity
    from mine
    order by embedding <=> query_embedding
    limit least(greatest(match_count, 1), 20);
$$;

-- The functions run with the caller's rights, so the policies still apply.
grant execute on function public.save_document(uuid, text, text, jsonb)
    to authenticated;
grant execute on function
    public.match_chunks(extensions.vector, uuid, integer)
    to authenticated;

notify pgrst, 'reload schema';
