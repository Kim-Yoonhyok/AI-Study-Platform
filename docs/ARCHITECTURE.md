# AI Study Platform — Architecture & Code Walkthrough

> A teaching-style guide to **every file** currently in this repo, what it does, and how the pieces fit together. Read top-to-bottom on your first pass.

---

## 0. The 60-second mental model

You are building a personal **RAG system** (Retrieval-Augmented Generation).

```
  ┌────────────┐   upload    ┌─────────────┐   enqueue   ┌───────────────┐
  │  Next.js   │ ──────────▶ │   FastAPI   │ ──────────▶ │ Redis (queue) │
  │  (web UI)  │             │  (server)   │             └──────┬────────┘
  └─────▲──────┘             └──────┬──────┘                    │
        │                           │  read/write               │ picks up job
        │  chat (RAG)               ▼                           ▼
        │                    ┌──────────────┐          ┌─────────────────┐
        │                    │  Postgres +  │◀─────────│ Celery worker   │
        └────────────────────│   pgvector   │  writes  │ runs ingestion  │
                             └──────┬───────┘ chunks   │   pipelines     │
                                    │                  └────────┬────────┘
                                    │                           │
                             ┌──────▼────────┐          ┌───────▼────────┐
                             │  MinIO / S3   │          │  Claude /      │
                             │ (original     │          │  Voyage APIs   │
                             │  PDFs etc.)   │          │  (embeddings)  │
                             └───────────────┘          └────────────────┘
```

Two big lifecycles to understand:

- **Ingestion**: upload → store original → extract text → chunk → embed → save to Postgres.
- **Querying**: user asks a question → search chunks → send top hits + question to Claude → parse `[S#]` citations → return answer.

A third integration — **MCP server** — lets Claude Desktop / claude.ai talk to this corpus directly, skipping our web UI.

---

## 1. Tech stack (and **why** each piece)

### Backend: Python 3.11+
Python was chosen for the ML-adjacent ecosystem (Marker, faster-whisper, Voyage/OpenAI clients, LangChain-free but comparable tooling).

- **FastAPI** — modern async web framework. Auto-generates OpenAPI docs at `/docs`. Used because of type-driven routing (Pydantic models are both request schemas and response schemas).
- **Uvicorn** — the ASGI server that actually runs FastAPI.
- **Pydantic v2 / pydantic-settings** — runtime type validation. Used for request/response models **and** for reading the `.env` config file.
- **SQLAlchemy 2.x** — the ORM (object-relational mapper). Lets us define Python classes that mirror DB tables and query with Python code instead of raw SQL.
- **psycopg (v3)** — the Postgres driver SQLAlchemy uses under the hood.
- **Alembic** — database migration tool. Creates versioned scripts (`0001_init.py`, `0002_add_foo.py`, …) so your schema evolves safely.
- **pgvector** — a Postgres extension that adds a `vector` column type and similarity-search operators (`<=>` for cosine distance). This is what makes our semantic search work **inside Postgres** rather than needing a separate vector DB (Pinecone, Weaviate, Chroma, etc.).
- **Celery** — distributed task queue. When a user uploads a 500-page PDF, we can't process it during the HTTP request (the browser would time out). Celery moves that work to a background worker process.
- **Redis** — a fast in-memory data store. Used here as the **message broker** for Celery (API → Redis → worker) and result backend.
- **boto3** — AWS SDK. We use it to talk to MinIO (local dev) and any S3-compatible storage (Supabase Storage / AWS S3 in prod) with the exact same code.
- **pypdf / pdfplumber** — pure-Python PDF readers for the low-fidelity fallback path.
- **Marker** (optional, heavy dep) — OSS PDF→Markdown converter that preserves LaTeX equations, tables, and figure references. This is why the PDF extractor is pluggable (`MARKER_MODE=local|mathpix|disabled`).
- **faster-whisper** — optimized Whisper implementation for audio transcription. Used as YouTube caption fallback.
- **yt-dlp** — download YouTube audio when captions are missing.
- **youtube-transcript-api** — fetch official YouTube captions (fast, free, no download).
- **anthropic** — official Claude SDK.
- **voyageai** — embeddings + reranker. Voyage is Anthropic's recommended embedding provider.
- **fastmcp** — framework for building Model Context Protocol servers that Claude Desktop / claude.ai can connect to.

### Frontend: TypeScript / Next.js 14
- **Next.js (App Router)** — React framework with file-system routing (`app/chat/page.tsx` becomes `/chat`). Used because it's the de-facto standard for modern React apps and has great Vercel deploy support.
- **React 18** — the UI library itself.
- **SWR** — data-fetching hook library. Handles caching, revalidation, and loading states.
- **Tailwind CSS** — utility-first CSS. Classes like `px-4 py-2 rounded bg-black` instead of writing custom CSS.
- **react-pdf** — (listed, not yet used) a component that renders PDFs inline and supports jumping to specific pages. Planned for citation click-through.

### Infra: Docker Compose (local)
- **pgvector/pgvector:pg16** — Postgres 16 image with pgvector pre-installed.
- **redis:7-alpine** — message broker.
- **minio/minio** — S3-compatible object storage for originals. MinIO is essentially "S3 you run on your laptop". Comes with a web console at http://localhost:9001.

### Why this stack over alternatives
| Alternative                   | Why not chosen                                                   |
|-------------------------------|------------------------------------------------------------------|
| Chroma / Pinecone (vector DB) | Extra service to run. Postgres + pgvector = one DB for everything. |
| LangChain                     | Adds abstractions we don't need; easier to understand direct SDK calls. |
| OpenAI GPT-4 for answers      | You want Claude + citations; Voyage is the recommended pairing.  |
| Background threads in FastAPI | Dies when the API restarts; Celery/Redis is durable.             |
| SQLite                        | No vector type, no server, doesn't scale to multiuser.           |

---

## 2. Repo layout (every top-level file and folder)

```
AI-Study-Platform/
├── .env.example            ← template for environment variables (copy to .env)
├── .gitignore
├── README.md               ← quickstart (the runnable instructions)
├── alembic.ini             ← Alembic config (points to migrations/ folder)
├── pyproject.toml          ← Python package definition + dependency list
│
├── infra/
│   ├── docker-compose.yml  ← spins up postgres, redis, minio, and a one-shot bucket creator
│   └── init.sql            ← runs on first postgres boot: CREATE EXTENSION vector, pg_trgm
│
├── migrations/             ← Alembic migration scripts
│   ├── env.py              ← Alembic's "where do I find the models?" entry point
│   ├── script.py.mako      ← template for new migration files
│   └── versions/
│       └── 0001_init.py    ← creates every table + every index
│
├── src/study_platform/     ← the actual Python package
│   ├── __init__.py
│   ├── config.py           ← Settings object, reads .env
│   │
│   ├── core/               ← shared building blocks used by api/ worker/ mcp/
│   │   ├── db.py           ← SQLAlchemy engine + session factory
│   │   ├── models.py       ← ORM classes: Document, Page, Chunk, IngestJob, Chat, Message
│   │   ├── schemas.py      ← Pydantic request/response models for the API
│   │   ├── storage.py      ← boto3 helpers: put_object / get_object / presign_get
│   │   ├── embeddings.py   ← Voyage embeddings + reranker (behind an interface)
│   │   ├── retrieval.py    ← hybrid search: pgvector + FTS, fused with RRF, optional rerank
│   │   └── prompts.py      ← the system prompts that force [S#] citations
│   │
│   ├── ingest/             ← turn an uploaded thing into chunks+embeddings
│   │   ├── chunking.py         ← 3 chunkers (heading-aware, question-aware, transcript)
│   │   ├── pdf_extract.py      ← pluggable PDF→Markdown (Marker | Mathpix | pypdf)
│   │   ├── common.py           ← helpers: save_pages, embed_and_save_chunks, set_stage
│   │   ├── pdf_textbook.py     ← pipeline for textbooks
│   │   ├── pdf_slides.py       ← pipeline for slide decks
│   │   ├── pdf_exam.py         ← pipeline for exam/problem-set PDFs
│   │   ├── youtube.py          ← pipeline for YouTube URLs
│   │   └── dispatcher.py       ← "which pipeline do I run for this kind?"
│   │
│   ├── worker/             ← Celery background processor
│   │   ├── celery_app.py   ← creates the Celery application
│   │   └── tasks.py        ← the @celery_app.task functions
│   │
│   ├── api/                ← FastAPI HTTP layer
│   │   ├── main.py         ← creates the FastAPI app, mounts routers, CORS, /health
│   │   ├── deps.py         ← shared dependencies: DB session + API-key auth
│   │   └── routers/
│   │       ├── upload.py   ← POST /upload/pdf, POST /upload/youtube
│   │       ├── library.py  ← GET /library, GET /library/{id}, GET /library/{id}/original-url
│   │       ├── jobs.py     ← GET /jobs/{id}, GET /jobs/by-document/{id}
│   │       └── chat.py     ← POST /chat (the RAG endpoint)
│   │
│   └── mcp/                ← standalone process exposing tools to Claude Desktop
│       └── server.py       ← FastMCP tools: list_documents, search_corpus, get_chunk, get_page
│
└── web/                    ← Next.js frontend
    ├── package.json
    ├── tsconfig.json
    ├── tailwind.config.ts
    ├── postcss.config.js
    ├── next-env.d.ts
    ├── .env.example
    ├── lib/api.ts          ← fetch wrapper that adds the X-API-Key header
    └── app/
        ├── layout.tsx      ← shared <nav> and global styles
        ├── globals.css     ← Tailwind directives
        ├── page.tsx        ← "/" landing page
        ├── upload/page.tsx ← "/upload" two forms: PDF + YouTube
        ├── library/page.tsx← "/library" document list
        └── chat/page.tsx   ← "/chat" the chat UI with citation chips
```

---

## 3. The data model (the most important thing to understand)

Look at [src/study_platform/core/models.py](src/study_platform/core/models.py). Every other file either reads or writes these tables.

### `documents` — the "library" entries
One row per ingested item. A **textbook** is a document, a **slide deck** is a document, a **YouTube video** is a document. Columns:
- `id` (UUID) — primary key.
- `kind` — enum: `textbook | slides | exam | youtube`. Determines which ingestion pipeline runs.
- `title`, `course_tag` — metadata for browsing/filtering.
- `source_uri` — the YouTube URL (for video kind).
- `original_path` — the S3/MinIO key of the original PDF (for PDF kinds).
- `status` — `pending | ingesting | ready | failed`. Frontend uses this to show a spinner.
- `metadata` (JSON) — pipeline-specific extras (e.g. video duration, question count).

### `pages` — a uniform "locatable unit"
This is a design trick. For PDFs, a page is literally a PDF page. For YouTube, a "page" is a time window (start_sec, end_sec). This means **citations have the same shape everywhere** — the chat router doesn't care about the content type.

- `document_id` (FK) — parent document.
- `page_number` — 1-indexed (PDF only; null for YouTube).
- `start_sec`, `end_sec` — time window (YouTube only; null for PDF).
- `raw_text`, `rendered_md` — extracted content. `rendered_md` is what chunking reads.
- `image_path` — (future) S3 key for a rendered page image, for the PDF viewer.

### `chunks` — the retrieval unit
This is what gets embedded and searched. Many chunks per page.
- `document_id` + `page_id` (both FKs) — so we can reach back up for citation info.
- `ord` — chunk ordering within the document.
- `text` — the actual content that goes into the LLM prompt.
- `token_count` — approximate (for budgeting).
- `embedding` — a `Vector(1024)` column (1024 floats). Voyage `voyage-3` produces 1024-dim vectors.
- `metadata` (JSON) — e.g. `{"question_number": 4}` for exam chunks, `{"start_sec": 120.5}` for video chunks.

Two indexes make search fast:
- **HNSW index** on `embedding` with cosine distance — for semantic search. HNSW = Hierarchical Navigable Small World, a graph structure that finds approximate nearest neighbors in O(log n).
- **GIN index** on `to_tsvector('english', text)` — for full-text (keyword) search.

### `ingest_jobs` — pipeline state
One row per ingestion run. Updated as the pipeline advances.
- `stage` enum: `queued → downloading → extracting → chunking → embedding → done` (or `failed`).
- `error` — captured exception message if `failed`.
- `logs` (JSON array) — progress log entries.

### `chats` + `messages` — conversation history
- A `chat` has optional scope (`scope_document_ids` or `scope_course_tag`) that restricts retrieval to a subset of the library.
- A `message` has `role` (`user | assistant`), `content`, and a `citations` JSON array — the structured list of `{doc_id, chunk_id, page, start_sec, end_sec, title, kind}` the frontend renders as chips.

---

## 4. End-to-end flow: uploading a PDF

Follow along with the code.

**User clicks "Upload PDF" in the browser** → `web/app/upload/page.tsx` `submitPdf()`:
```ts
fd.set("file", file); fd.set("kind", "textbook");
await apiFetch("/upload/pdf", { method: "POST", body: fd });
```

**Hits FastAPI** → [src/study_platform/api/routers/upload.py](src/study_platform/api/routers/upload.py) `upload_pdf()`:
1. Validates `kind` ∈ {textbook, slides, exam}.
2. Reads the file bytes.
3. `put_object(key, body)` → uploads to MinIO under `documents/<uuid>/filename.pdf`.
4. Inserts a `Document` row (status=`pending`).
5. Inserts an `IngestJob` row (stage=`queued`).
6. `ingest_run.delay(str(job.id))` — pushes the job ID to Redis.
7. Returns `{document_id, job_id}` immediately. The HTTP request ends here.

**Celery worker picks up the job** → [src/study_platform/worker/tasks.py](src/study_platform/worker/tasks.py) `ingest_run(job_id)`:
1. Opens a DB session.
2. Flips `document.status` to `ingesting`.
3. Calls `run_pipeline(db, document, job)`.

**Dispatcher routes by kind** → [src/study_platform/ingest/dispatcher.py](src/study_platform/ingest/dispatcher.py):
```python
_PIPELINES = {
    DocumentKind.textbook: pdf_textbook.run,
    DocumentKind.slides:   pdf_slides.run,
    DocumentKind.exam:     pdf_exam.run,
    DocumentKind.youtube:  youtube.run,
}
```

**Pipeline runs** → e.g. [src/study_platform/ingest/pdf_textbook.py](src/study_platform/ingest/pdf_textbook.py):
1. `set_stage(JobStage.downloading)` + `get_object(original_path)` → fetch bytes from MinIO.
2. `set_stage(extracting)` + `extract_pdf(tmp_path)` → Marker returns per-page Markdown (with LaTeX equations intact).
3. `set_stage(chunking)` + `save_pages(...)` → one `pages` row per PDF page.
4. For each page, `heading_aware_chunks(markdown)` splits at `##`/`###` boundaries into ~800-token pieces with 100-token overlap, attaches `page_number` in metadata.
5. `set_stage(embedding)` + `embed_and_save_chunks(...)` → batches 64 texts to Voyage, gets back 1024-dim vectors, inserts `chunks` rows.
6. `document.status = ready`; `set_stage(done)`.

**Meanwhile the frontend polls `/jobs/{id}`** (not wired up yet, but the endpoint exists) and the status on the library page updates from `ingesting → ready`.

### What's different for each `kind`
| Kind       | Extractor call                 | Chunker                   | Extra metadata stored                 |
|------------|--------------------------------|---------------------------|---------------------------------------|
| `textbook` | Marker → per-page MD           | heading_aware_chunks      | `section` heading path                |
| `slides`   | Marker → per-slide MD          | one chunk == one slide    | `slide_number`                        |
| `exam`     | Marker → concat all pages      | question_aware_chunks     | `question_number` (detected by regex) |
| `youtube`  | youtube-transcript-api → fallback to faster-whisper | transcript_windows (~60s)| `start_sec`, `end_sec`, `video_id`   |

---

## 5. End-to-end flow: asking a question

**User types in /chat** → `web/app/chat/page.tsx`:
```ts
await apiFetch("/chat", { method: "POST", body: JSON.stringify({
  chat_id, message, mode: "chat" | "problem_set"
})});
```

**Hits FastAPI** → [src/study_platform/api/routers/chat.py](src/study_platform/api/routers/chat.py) `chat()`:
1. Load or create a `Chat` row.
2. Persist the user's message to `messages` table.
3. **Retrieve sources** — `hybrid_search(db, query=payload.message, top_k=8, ...)`.
4. **Format sources as `[S1] [S2] ...`** — `format_sources(retrieved)` produces:
   ```
   [S1] Calculus Early Transcendentals (textbook, page 142)
   The derivative of e^x is e^x...
   
   [S2] Lecture 3 slides (slides, page 7)
   Chain rule: d/dx f(g(x)) = f'(g(x)) · g'(x)
   ```
5. **Build the system prompt** — injects sources into `SYSTEM_CHAT` or `SYSTEM_PROBLEM_SET` (which includes the rule: "Every factual claim MUST end with [S#] tags. Do NOT invent tags.").
6. **Call Claude** — `anthropic.messages.create(model=..., system=system, messages=prior)`.
7. **Parse citations** — `_resolve_citations(content, retrieved)` regex-extracts every `[S#]` in the response and maps it back to the `Retrieved` objects, producing structured `Citation` records with `{doc_id, chunk_id, page | start_sec/end_sec, title, kind}`.
8. Persist the assistant message + citations JSON.
9. Return `{chat_id, message_id, content, citations}` to the frontend.

**Frontend renders** → each citation becomes a chip below the message:
```
[S1] Calculus Early Transcendentals p.142
[S2] Lecture 3 slides p.7
```

### How hybrid search works
Open [src/study_platform/core/retrieval.py](src/study_platform/core/retrieval.py):

1. **Embed the query** once using Voyage (`input_type="query"` — this tells Voyage to produce a query-optimized embedding, different from document-mode).
2. **Vector search** — `ORDER BY embedding <=> qvec LIMIT 20`. The `<=>` operator is pgvector's cosine distance.
3. **FTS search** — `ORDER BY ts_rank(to_tsvector(text), plainto_tsquery(q)) DESC LIMIT 20`. Postgres native keyword search.
4. **Reciprocal Rank Fusion (RRF)** combines the two ranked lists. Formula per chunk: `score = Σ 1 / (60 + rank_in_list)`. A chunk that ranks well in both lists wins.
5. **(Optional) Voyage Reranker** — takes the top-20 candidate texts plus the query, asks Voyage's cross-encoder to rescore, returns the top-8. This dramatically improves precision for hard queries.

### Why the `[S#]` tag trick?
LLMs love to hallucinate citations ("see page 47 of Stewart"). The trick is:
- Give the model a **closed list** of labeled sources `[S1] ... [S8]`.
- Forbid any other tags.
- Post-process: any `[S3]` in the response maps **deterministically** to the chunk we already have — no hallucination possible.
- Unresolvable tags get silently dropped.

---

## 6. The MCP server (an alternative way to use the corpus)

Open [src/study_platform/mcp/server.py](src/study_platform/mcp/server.py).

**MCP (Model Context Protocol)** is Anthropic's open standard for exposing tools to Claude. When you register this server in `~/Library/Application Support/Claude/claude_desktop_config.json`, Claude Desktop launches `study-mcp` as a subprocess and can call these functions:

- `list_documents(kind?, course_tag?)` — returns your library.
- `search_corpus(query, doc_ids?, k?)` — the same hybrid search as the in-app chat.
- `get_chunk(chunk_id)` — fetch a specific chunk.
- `get_page(document_id, page_number)` — fetch a full page.

So you get **two** ways to query your corpus:
1. **In-app chat** — our web UI. We own the retrieval, we own the prompt, we parse the citations.
2. **Claude Desktop via MCP** — Claude decides when to call `search_corpus`. You get Claude's built-in UI, artifacts, etc. You don't pay per-token because you're using your Claude.ai subscription.

Both share the same DB and the same `hybrid_search()` function.

---

## 7. File-by-file reference

Short descriptions of what each file does. Pair this with reading the actual code.

### Config / packaging
- **[pyproject.toml](pyproject.toml)** — defines the `study_platform` package, lists all pip dependencies, declares CLI entry points (`study-api`, `study-worker`, `study-mcp`). When you run `pip install -e .`, these become shell commands.
- **[.env.example](.env.example)** — the template for secrets and tunable config. Copy to `.env` and fill in.
- **[alembic.ini](alembic.ini)** — tells Alembic "migrations live in `migrations/`" and "use `src/` as part of the Python path".

### Infrastructure
- **[infra/docker-compose.yml](infra/docker-compose.yml)** — declares 4 containers:
  - `postgres` (pgvector/pg16 image) on :5432.
  - `redis` on :6379.
  - `minio` on :9000 (API) and :9001 (console UI).
  - `minio-init` — a one-shot helper that creates the `study-platform` bucket.
- **[infra/init.sql](infra/init.sql)** — runs automatically on first Postgres boot. Enables the `vector` and `pg_trgm` extensions.

### Migrations
- **[migrations/env.py](migrations/env.py)** — Alembic boilerplate that imports `Base.metadata` from our models so `alembic revision --autogenerate` works.
- **[migrations/script.py.mako](migrations/script.py.mako)** — the Jinja template for generated migration files.
- **[migrations/versions/0001_init.py](migrations/versions/0001_init.py)** — creates all 6 tables, enums (`document_kind`, `document_status`, `job_stage`), and both indexes (HNSW on embeddings, GIN on text FTS).

### Core package
- **[src/study_platform/config.py](src/study_platform/config.py)** — `Settings` class using `pydantic-settings`. Reads `.env` with type coercion. `get_settings()` is `@lru_cache`-d so it's parsed once per process.
- **[src/study_platform/core/db.py](src/study_platform/core/db.py)** — creates the SQLAlchemy `engine`, `SessionLocal` factory, and the `Base` declarative class that every model inherits from.
- **[src/study_platform/core/models.py](src/study_platform/core/models.py)** — the ORM classes for every table (`Document`, `Page`, `Chunk`, `IngestJob`, `Chat`, `Message`). Also defines the Python enums (`DocumentKind`, etc.) and the two chunk indexes.
- **[src/study_platform/core/schemas.py](src/study_platform/core/schemas.py)** — Pydantic models for API I/O. Note `model_config = {"from_attributes": True}` lets us pass SQLAlchemy objects directly and have Pydantic serialize them.
- **[src/study_platform/core/storage.py](src/study_platform/core/storage.py)** — thin boto3 wrappers: `put_object`, `get_object`, `presign_get` (generates a time-limited URL the frontend can hit directly).
- **[src/study_platform/core/embeddings.py](src/study_platform/core/embeddings.py)** — the `EmbeddingProvider` and `RerankProvider` abstract bases + a `VoyageEmbeddings` / `VoyageReranker` implementation. `get_embedding_provider()` reads settings and picks one. Designed so adding OpenAI or a local model is a 20-line class.
- **[src/study_platform/core/retrieval.py](src/study_platform/core/retrieval.py)** — `hybrid_search()`. Runs two SQL queries (vector + FTS), fuses with RRF, optionally reranks, returns a list of `Retrieved` objects with everything a citation needs.
- **[src/study_platform/core/prompts.py](src/study_platform/core/prompts.py)** — two prompt templates (`SYSTEM_CHAT`, `SYSTEM_PROBLEM_SET`) and a `format_sources()` helper that numbers chunks `[S1] [S2] ...` and annotates them with page/timestamp.

### Ingestion pipelines
- **[src/study_platform/ingest/chunking.py](src/study_platform/ingest/chunking.py)** — three chunkers:
  - `heading_aware_chunks(md, target=800, overlap=100)` — splits on `#`/`##`/`###` headings, tracks a heading path (e.g. "Chapter 3 > Derivatives > Chain Rule"), packs paragraphs into target-sized chunks with tail overlap.
  - `question_aware_chunks(md)` — regex matches `1.`, `Q2)`, `Problem 3:` etc. Each match starts a new chunk. Falls back to heading_aware if fewer than 2 questions detected.
  - `transcript_windows(segments, window=60, overlap=10)` — sliding time-based window over ASR/caption segments.
- **[src/study_platform/ingest/pdf_extract.py](src/study_platform/ingest/pdf_extract.py)** — `extract_pdf(path)` dispatch. Marker if installed and `MARKER_MODE=local`, else pypdf fallback.
- **[src/study_platform/ingest/common.py](src/study_platform/ingest/common.py)** — pipeline helpers every pipeline uses:
  - `set_stage(db, job, stage, log=...)` — advances the job state machine.
  - `fail_job(db, job, err)` — marks a job failed with error text.
  - `save_pages(db, document, pages)` — bulk-inserts `pages` rows.
  - `embed_and_save_chunks(db, document, drafts, batch=64)` — batches calls to Voyage, attaches embeddings, inserts `chunks` rows.
- **[src/study_platform/ingest/pdf_textbook.py](src/study_platform/ingest/pdf_textbook.py)** — orchestrates the textbook flow described in §4. Heading-aware chunking.
- **[src/study_platform/ingest/pdf_slides.py](src/study_platform/ingest/pdf_slides.py)** — same but one chunk per page (per slide).
- **[src/study_platform/ingest/pdf_exam.py](src/study_platform/ingest/pdf_exam.py)** — concatenates pages before chunking (questions can span pages), then question-aware chunks, and does a best-effort page attribution for each question.
- **[src/study_platform/ingest/youtube.py](src/study_platform/ingest/youtube.py)** — tries `YouTubeTranscriptApi.get_transcript(video_id)`, falls back to `yt-dlp` + `faster-whisper` if no captions. Emits timestamped `transcript_windows`.
- **[src/study_platform/ingest/dispatcher.py](src/study_platform/ingest/dispatcher.py)** — the `_PIPELINES` dict mapping `DocumentKind` → pipeline function. One function, `run_pipeline()`.

### Worker
- **[src/study_platform/worker/celery_app.py](src/study_platform/worker/celery_app.py)** — creates the Celery instance pointed at Redis. `task_acks_late=True` means a crashed worker doesn't lose jobs (another worker retries).
- **[src/study_platform/worker/tasks.py](src/study_platform/worker/tasks.py)** — defines `@celery_app.task ingest_run(job_id)`. The API calls `ingest_run.delay(...)`; Celery serializes the call, Redis stores it, the worker pops it and runs it.

### API
- **[src/study_platform/api/main.py](src/study_platform/api/main.py)** — creates the FastAPI app, adds CORS (so the Next.js dev server on :3000 can call it), mounts all 4 routers, defines `/health`.
- **[src/study_platform/api/deps.py](src/study_platform/api/deps.py)** — FastAPI dependency injection:
  - `db_session()` — opens a SQLAlchemy session per request, closes it at the end.
  - `require_api_key()` — compares the `X-API-Key` header against `settings.api_key`. Applied to every router via `dependencies=[Auth]`.
- **[src/study_platform/api/routers/upload.py](src/study_platform/api/routers/upload.py)** — two endpoints: `POST /upload/pdf` (multipart) and `POST /upload/youtube` (JSON). Both create a Document + IngestJob and enqueue the worker.
- **[src/study_platform/api/routers/library.py](src/study_platform/api/routers/library.py)** — list/filter/fetch documents + get a presigned URL for the original file.
- **[src/study_platform/api/routers/jobs.py](src/study_platform/api/routers/jobs.py)** — poll a job's status by ID, or list jobs for a document.
- **[src/study_platform/api/routers/chat.py](src/study_platform/api/routers/chat.py)** — the `/chat` endpoint described in §5.

### MCP
- **[src/study_platform/mcp/server.py](src/study_platform/mcp/server.py)** — FastMCP server with 4 `@mcp.tool()` decorated functions. `run()` starts the stdio transport that Claude Desktop connects to.

### Frontend
- **[web/package.json](web/package.json)** — `next dev` / `build` / `start` scripts, dependencies.
- **[web/tsconfig.json](web/tsconfig.json)** — TypeScript config with `@/*` path alias.
- **[web/tailwind.config.ts](web/tailwind.config.ts)** — Tailwind JIT scan paths.
- **[web/app/layout.tsx](web/app/layout.tsx)** — every page is wrapped in this. Renders the top nav.
- **[web/app/globals.css](web/app/globals.css)** — Tailwind directives + base styles.
- **[web/app/page.tsx](web/app/page.tsx)** — the "/" landing page.
- **[web/app/upload/page.tsx](web/app/upload/page.tsx)** — two forms (PDF + YouTube). On submit, builds FormData/JSON and calls `apiFetch`.
- **[web/app/library/page.tsx](web/app/library/page.tsx)** — SWR-powered document table.
- **[web/app/chat/page.tsx](web/app/chat/page.tsx)** — message list + input box + citation chips.
- **[web/lib/api.ts](web/lib/api.ts)** — `apiFetch<T>(path, init)`: prefixes `/api`, injects `X-API-Key` from `localStorage`, throws on non-2xx.

---

## 8. Known gaps & why this doesn't actually run yet

From the previous conversation turn, honest status:

1. **Deps not installed** — you haven't run `pip install -e .` or `npm install`.
2. **Services not started** — `docker compose up` hasn't been run.
3. **`/api` rewrite missing in Next.js** — `web/lib/api.ts` calls `/api/...` but there's no `next.config.js` proxying it to `http://localhost:8000`. I'll add that when you ask me to make it actually run.
4. **Unverified in practice** — the hybrid search SQL, Marker's output format, YouTube API shape, and Celery task registration all compile but haven't been executed against real services.
5. **No streaming chat** — `/chat` is request/response; you get the whole answer in one shot.
6. **No PDF viewer** — citation chips display text but don't jump to a page.
7. **No tests** — zero coverage.

---

## 9. How to read this codebase in order

For maximum understanding, open files in this sequence:

1. **[pyproject.toml](pyproject.toml)** — see the dependency list; now you know the "vocabulary" of tools we use.
2. **[src/study_platform/config.py](src/study_platform/config.py)** — see every tunable knob.
3. **[src/study_platform/core/models.py](src/study_platform/core/models.py)** — the data model is the system. Everything else operates on these tables.
4. **[migrations/versions/0001_init.py](migrations/versions/0001_init.py)** — confirm your mental model against the actual SQL DDL (including the HNSW + FTS indexes).
5. **[src/study_platform/ingest/chunking.py](src/study_platform/ingest/chunking.py)** — small, pure, testable. A good warm-up.
6. **[src/study_platform/ingest/pdf_textbook.py](src/study_platform/ingest/pdf_textbook.py)** — read one full pipeline top-to-bottom. The others are variations.
7. **[src/study_platform/core/retrieval.py](src/study_platform/core/retrieval.py)** — the heart of RAG. Step through the RRF math by hand.
8. **[src/study_platform/core/prompts.py](src/study_platform/core/prompts.py)** — understand the `[S#]` contract with Claude.
9. **[src/study_platform/api/routers/chat.py](src/study_platform/api/routers/chat.py)** — see the RAG loop assembled: retrieve → format → call Claude → parse tags → persist.
10. **[src/study_platform/mcp/server.py](src/study_platform/mcp/server.py)** — see how the same building blocks power a completely different surface (Claude Desktop).
11. **[web/app/chat/page.tsx](web/app/chat/page.tsx)** — see the client side of the RAG endpoint.

---

## 10. Glossary

- **RAG** — Retrieval-Augmented Generation. Find relevant docs, then ask the LLM with those docs in context.
- **Embedding** — a fixed-length vector of floats that represents the semantic meaning of text. Similar meanings → nearby vectors.
- **Cosine similarity / distance** — how close two vectors point in the same direction. `1 - cos` = cosine distance.
- **HNSW** — an approximate nearest-neighbor index. Way faster than exact search for >10k vectors.
- **FTS** — Full-Text Search. Postgres's keyword-based search with stemming and ranking (`tsvector`, `tsquery`, `ts_rank`).
- **RRF** — Reciprocal Rank Fusion. A simple method to merge two ranked lists. No tuning required; works well in practice.
- **Reranker** — a smaller specialized model that scores `(query, document)` pairs more precisely than embedding similarity. Expensive per-item but you only run it on top-20 candidates.
- **MCP** — Model Context Protocol. Anthropic's standard for plugging tools into Claude.
- **Celery task** — a Python function decorated with `@celery_app.task`. Calling `fn.delay(args)` enqueues it; a worker executes it.
- **Alembic migration** — a versioned Python script that applies a schema change. `alembic upgrade head` brings a DB up to date.
- **Presigned URL** — an S3 URL with baked-in temporary credentials. Lets the browser GET an S3 object without any auth header.
- **ORM** — Object-Relational Mapper. Lets you treat DB rows as Python objects.
- **ASGI** — Asynchronous Server Gateway Interface. The async Python web standard (FastAPI speaks it; Uvicorn serves it).

That's the whole system. Start with the data model, then walk one pipeline, then the retrieval+chat loop, and everything else falls into place.
