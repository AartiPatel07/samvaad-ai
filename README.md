# Samvaad AI

**Let your documents speak.**

Live app: https://samvaad-ai-flame.vercel.app

A document question-answering app built with Retrieval-Augmented Generation (RAG).
Upload PDFs, ask questions, and get answers with source page numbers.

**Status: deployed on Vercel.**

## Problem statement
Finding one fact in long documents is slow, and a normal chatbot has not read your
files. Samvaad AI will answer from your documents and show where each answer came from.

## Features
| Feature | Status |
|---|---|
| Validated configuration from `.env` | Done |
| Gemini call through LangChain, with logging and error handling | Done |
| PDF loading, chunking, embeddings | Done |
| Supabase storage and vector search | Done |
| Answers with cited pages, and "I don't know" | Done |
| FastAPI endpoints with streamed answers | Done |
| Login tokens and Row Level Security | Done |
| Web page: sign up, log in, upload, delete, streamed chat | Done |
| Rate limits, request logging, evaluation | Done |
| Deployment on Vercel | Done |

## Technology stack
Python 3.12, LangChain, Google Gemini API, pypdf, Supabase (Postgres + pgvector), FastAPI, Uvicorn, Pydantic, pytest.
Supabase Auth.
HTML, CSS, JavaScript (no build step).
Hosted on Vercel.

## Architecture
Current:

```text
Chat:      scripts/check_gemini.py -> app/rag/llm.py -> Gemini
Ingestion: PDF -> loader.py -> splitter.py -> embeddings.py -> Gemini embeddings
Storage:   chunks + vectors -> db/store.py -> Supabase (pgvector)
Answer:    question -> embeddings.py -> db/store.py -> rag/answer.py -> Gemini
           (rag/pipeline.py joins these steps)
API:       HTTP -> app/main.py -> app/api/routes.py -> ingest.py / pipeline.py
Settings:  .env -> app/config.py (used by all)
```

Target:

```text
Browser -> FastAPI (Vercel) -> Gemini API
   |             |
   +--> Supabase Auth / Storage / Postgres + pgvector
```

## Folder structure
```text
app/
  config.py          settings and validation
  core/logging.py    logging setup
  rag/llm.py         model creation and questions
  rag/loader.py      PDF to page text
  rag/splitter.py    pages to chunks
  rag/embeddings.py  chunks to vectors
  rag/answer.py      prompt, answer and citations
  rag/pipeline.py    embed, search, answer
  rag/ingest.py      load, split, embed, save
  main.py            FastAPI app and error handling
  api/               routes, schemas, dependencies
public/
  index.html         landing, sign-in and workspace markup
  styles.css         design system, light and dark, responsive
  theme.js           applies the theme before the page is drawn
  app.js             routing, sign-in, sidebar, settings
  chat.js            streamed answers and citations
  library.js         upload (drag and drop) and documents
  scope.js           choosing which documents to search
  markdown.js        safe answer formatting
  api.js, auth.js    API calls and Supabase sign-in
  ui.js, favicon.svg helpers and logo
  db/store.py        save and search in Supabase
sql/
  001_schema.sql     tables, index, functions, permissions
  002_auth.sql       per-user security policies
  003_document_filter.sql  search only chosen documents
  004_rate_limits.sql      rate limit tables and function
eval/
  dataset.json       evaluation pages and questions
scripts/
  check_gemini.py    first Gemini call
  ingest_pdf.py      load, split, embed one PDF
  make_sample_pdf.py creates a fictional test PDF
  search_documents.py finds the closest saved chunks
  ask.py             answers a question with sources
  evaluate.py        measures retrieval and answer quality
  login.py           sign in and print a token
  check_isolation.py two-user security check
  build_docs.py      builds the documentation PDF
tests/               offline unit tests
docs/                documentation source and PDF
```

## Installation
Requires [uv](https://docs.astral.sh/uv/) and a free Gemini API key.

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
```

## Environment setup
Create a key at [Google AI Studio](https://aistudio.google.com), copy the template
(skip if `.env` already exists), and put your key in `.env`:

```powershell
Copy-Item .env.example .env
```

## Database setup
1. Create a project at [supabase.com](https://supabase.com).
2. Open **SQL Editor**, paste all of `sql/001_schema.sql`, and run it.
3. Put the **Project URL** and a **secret key** (`sb_secret_...`, from the API keys
   settings) in `.env` as `SUPABASE_URL` and `SUPABASE_SECRET_KEY`.

The secret key bypasses Row Level Security. Keep it on the server only.

## Login setup
1. Run `sql/002_auth.sql` in the Supabase SQL Editor (after `001_schema.sql`).
2. Put the **publishable key** (`sb_publishable_...`) in `.env` as
   `SUPABASE_PUBLISHABLE_KEY`.
3. In **Authentication > Users**, add two test users with "Auto Confirm User".
4. Check isolation, then get a token for the API:

```powershell
.venv\Scripts\python.exe -m scripts.check_isolation first@example.com second@example.com
```
```powershell
.venv\Scripts\python.exe -m scripts.login first@example.com
```

In http://127.0.0.1:8000/docs, click **Authorize** and paste the token.

The command line scripts `ingest_pdf --save`, `search_documents` and `ask` use the
secret key and `LOCAL_OWNER_ID`. Set it to your user id, which `login` prints.
Documents saved before this step belong to the old test owner and are not visible
to signed-in users.

Then run `sql/003_document_filter.sql`, which lets a search be limited to chosen
documents. If you re-run `001` or `002` later, run `003` again.

## Rate limits
Run `sql/004_rate_limits.sql`. The API refuses questions and uploads until you do.

| Action | Per user | All users together |
|---|---|---|
| Question | 10 a minute, 100 a day | 400 a day |
| Upload | 10 an hour | 100 a day |

Change them in the `rate_limit_rules` table. A blocked request gets status 429 with a
`Retry-After` header. The command line scripts are not limited.

## Logging
Each request gets an id, returned as `X-Request-ID` and written on its log lines with
method, path, status and time. Questions, file contents and emails are not logged.

## Evaluation
```powershell
.venv\Scripts\python.exe -m scripts.evaluate
```
Writes [docs/evaluation_report.md](docs/evaluation_report.md). Latest run with
`gemini-3.5-flash-lite` on 18 questions over 12 short fictional pages: right page
first 14/14, correct answers 14/14, right page cited 14/14, unanswerable refused 4/4.
The set is small and easy, so this shows no failures on it, not that answers are
always right.

## Deploy to Vercel
1. Run the four files in `sql/` on your Supabase project.
2. Import the GitHub repository in Vercel. The FastAPI app in `app/main.py` is
   detected, and `public/` is served as static files.
3. Add the environment variables `GEMINI_API_KEY`, `GEMINI_MODEL`, `SUPABASE_URL`
   and `SUPABASE_PUBLISHABLE_KEY`. The secret key is not needed by the web app.
4. Deploy, then set your Vercel address as the Site URL in Supabase under
   Authentication > URL Configuration, so confirmation emails link to it.

## Configuration
| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | required | API key (`GOOGLE_API_KEY` also works) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Chat model ID |
| `REQUEST_TIMEOUT_SECONDS` | `30` | Time limit for one request |
| `MAX_RETRIES` | `2` | Retry limit, 0 to 5 |
| `LOG_LEVEL` | `INFO` | DEBUG, INFO, WARNING or ERROR |
| `EMBEDDING_MODEL` | `gemini-embedding-001` | Embedding model ID |
| `EMBEDDING_DIMENSIONS` | `768` | Vector length, 128 to 3072 |
| `CHUNK_SIZE` | `1000` | Maximum characters per chunk |
| `CHUNK_OVERLAP` | `150` | Maximum repeated characters, below chunk size |
| `MAX_PDF_MB` | `10` | Largest accepted file |
| `MAX_CHUNKS` | `300` | Largest number of chunks embedded per file |
| `SUPABASE_URL` | none | Project URL |
| `SUPABASE_SECRET_KEY` | none | Server-side secret key |
| `TOP_K` | `4` | Chunks returned by a search, 1 to 20 |
| `SUPABASE_PUBLISHABLE_KEY` | none | Required by the API |
| `LOCAL_OWNER_ID` | test id | Owner used by command line scripts |


## Execution
```powershell
.venv\Scripts\python.exe -m scripts.check_gemini "What is RAG?"
```
```powershell
.venv\Scripts\python.exe -m scripts.make_sample_pdf
```
```powershell
.venv\Scripts\python.exe -m scripts.ingest_pdf data\sample_handbook.pdf
```
```powershell
.venv\Scripts\python.exe -m scripts.ingest_pdf data\sample_handbook.pdf --save
```
```powershell
.venv\Scripts\python.exe -m scripts.search_documents "How many paid leaves do I get?"
```
```powershell
.venv\Scripts\python.exe -m scripts.ask "How many paid leaves do I get?"
```
```powershell
.venv\Scripts\python.exe -m pytest -v
```
```powershell
.venv\Scripts\python.exe -m scripts.build_docs
```

## Web app
Start the server (command below) and open http://127.0.0.1:8000.

- Landing page, sign-in and sign-up
- Chat with formatted answers, clickable citations, source cards, copy and stop
- Library with drag and drop, upload progress, search, sort and delete
- Search all documents, or choose some of them (up to 20) for the next questions
- Upload from the chat: the new file is selected automatically
- Settings with profile, theme (light, dark, system) and sign out
- Collapsible sidebar; works on desktop, tablet and phone

Sign-up uses Supabase, which by default asks you to confirm your email. The chat is
kept only until you reload, start a new chat or sign out.

## API
Start the server, then open http://127.0.0.1:8000/docs to try it.

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

| Method and path | Purpose | Success |
|---|---|---|
| `GET /api/health` | Server is running | 200 |
| `POST /api/documents` | Upload a PDF (form field `file`, up to 4 MB) | 201 new, 200 duplicate |
| `GET /api/documents` | List documents | 200 |
| `DELETE /api/documents/{id}` | Delete a document | 204 |
| `POST /api/ask` | `{"question": "...", "document_ids": [...]}` (ids optional), full answer | 200 |
| `POST /api/ask/stream` | Same input, Server-Sent Events `token`, `done`, `error` | 200 |

`GET /api/me` returns the signed-in user and `GET /api/config` returns the public
settings. Every endpoint except health and config needs
`Authorization: Bearer <token>`.

Errors: 400 bad file, 401 not logged in, 404 not found, 413 too large, 422 invalid input, 429 limit reached, 502 a
required service failed.

`MAX_UPLOAD_MB` (default 4, at most 4.5) limits uploads through the API.

## Input and output
Real output for the sample PDF:

```text
Every full-time employee receives 18 paid leave days in a calendar year [1, 2].

Sources:
  [1] sample_handbook.pdf, page 1
  [2] sample_handbook.pdf, page 1
```

A question the document cannot answer returns:
`I don't know based on the documents you uploaded.`

## Results and evaluation
Measured on Python 3.12.13, Windows 11:

- 107 tests pass with 94% line coverage of `app/`, including Row Level Security on a local Postgres with pgvector.
- The screens were checked in a browser against a local mock (login, wrong password,
  upload, delete, streamed answer, logout, phone width). The interface and
  document selection were then checked with a real account.
- On hosted Supabase with two real users, all 5 isolation checks passed. The
  logged error code 42501 during that run is the expected rejection of the last check.
- Every API endpoint was called on a local server with real services. A long streamed
  answer sent its first byte after 1.1 s and finished after 4.5 s.
- Live with `gemini-3.5-flash-lite`: 2 answerable questions answered with the correct
  page, 2 unanswerable questions refused, 1 Hindi question answered in Hindi, and
  1 injected instruction ignored. Answers took 1.2 to 6.1 s. This is a smoke test.
- In the same session `gemini-3.8-flash` failed with 504 on all 6 requests.
- Verified on hosted Supabase with the sample PDF: save, duplicate skip, owner
  isolation, and the expected page ranked first for 3 of 3 questions
  (similarity 0.70 to 0.75). This is a smoke test, not an evaluation.
- Sample PDF: 3 pages, 4 chunks, a 4 x 768 matrix, about 0.9 s for embedding.
- `gemini-3.5-flash-lite` answered in 5.6 s. `gemini-3.8-flash` answered once in
  47 s and timed out on two earlier attempts (30 s and 90 s limits).
- Retrieval and answer quality are not measured yet (Phase 8).

## Limitations
- No password reset screen.
- Uploads go through the API (4 MB), not directly to Supabase Storage.
- Search compares all of one user's chunks exactly; the HNSW index is not used.
- A hosted free project pauses after a week of inactivity.
- A citation shows which chunk the model named. It does not prove the chunk supports
  the sentence.
- Each question is independent; there is no chat memory.
- Scanned and password-protected PDFs are rejected. Tables and multi-column layouts
  may be extracted in the wrong order.
- A chunk never spans two pages.
- Free-tier rate limits apply. On the free tier Google may use submitted content to
  improve its products, so do not send confidential data.

## Future improvements
Direct uploads to storage, saved chat history,
deployment, and possibly Hindi question answering.
