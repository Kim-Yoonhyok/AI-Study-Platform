# AI Study Platform

Single-user web app that ingests school materials (textbook PDFs, slide decks, exam/problem-set PDFs, YouTube links) into a typed pipeline, stores extracted content + embeddings in Postgres + pgvector, and exposes that corpus to Claude two ways:

1. **In-app chat** — retrieval-augmented answers via the Anthropic API with `[S#]` citations resolved to document + page / timestamp.
2. **MCP server** — Claude Desktop / claude.ai can call `list_documents`, `search_corpus`, `get_chunk`, `get_page` directly.

## Architecture

- **Backend**: FastAPI (`study_platform.api`) + Celery worker (`study_platform.worker`) + MCP server (`study_platform.mcp`).
- **DB**: Postgres with `pgvector` + `pg_trgm`. Single store for docs, pages, chunks (HNSW + GIN FTS), embeddings, chat history.
- **Object storage**: S3-compatible (MinIO locally; Supabase Storage in prod).
- **Queue**: Redis (Celery broker).
- **Frontend**: Next.js (App Router) in [web/](web/).
- **PDF extraction**: [Marker](https://github.com/VikParuchuri/marker) (OSS, math/table/figure fidelity). Fallback: `pypdf` (text only). Swap in Mathpix via config.
- **YouTube**: `youtube-transcript-api` → `faster-whisper` fallback.
- **Embeddings / rerank**: Voyage (`voyage-3` + `rerank-2`). Provider is swappable.

## Layout

```
src/study_platform/
  api/          FastAPI app + routers (upload, library, jobs, chat)
  worker/       Celery app + tasks
  mcp/          FastMCP server
  core/         db, models, schemas, embeddings, retrieval, prompts, storage
  ingest/       pipelines: pdf_textbook, pdf_slides, pdf_exam, youtube + shared chunking
web/            Next.js frontend
migrations/     Alembic
infra/          docker-compose.yml (pgvector, redis, minio)
```

## Quickstart (local)

### 1. Start services

```bash
cd infra && docker compose up -d
```

This brings up Postgres (pgvector), Redis, and MinIO with a `study-platform` bucket.

### 2. Configure env

```bash
cp .env.example .env
# Fill in ANTHROPIC_API_KEY and VOYAGE_API_KEY (at minimum)
```

### 3. Install Python deps

Recommended: [uv](https://docs.astral.sh/uv/).

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
# Optional for high-fidelity PDF extraction (pulls torch):
uv pip install -e ".[marker]"
```

### 4. Run migrations

```bash
alembic upgrade head
```

### 5. Start backend

```bash
# In one terminal — API
study-api
# In another — Celery worker
study-worker
```

### 6. Start frontend

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000. In the browser console run:

```js
localStorage.setItem("study_api_key", "dev-local-key-change-me")
```

(matches `API_KEY` in [.env.example](.env.example)).

### 7. (Optional) Register MCP server with Claude Desktop

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "study-platform": {
      "command": "/absolute/path/to/.venv/bin/study-mcp",
      "env": {
        "DATABASE_URL": "postgresql+psycopg://study:study@localhost:5432/study",
        "VOYAGE_API_KEY": "...",
        "ANTHROPIC_API_KEY": "..."
      }
    }
  }
}
```

Restart Claude Desktop. It will discover `list_documents`, `search_corpus`, `get_chunk`, `get_page`.

## Pipelines

Each pipeline normalizes to `documents -> pages -> chunks (+ embeddings)`, so retrieval is uniform across types.

| Kind        | Extractor                      | Chunking                                    | Citations              |
|-------------|--------------------------------|---------------------------------------------|------------------------|
| `textbook`  | Marker (MD + LaTeX + figures)  | Heading-aware, ~800 tok, 100 overlap        | document + page        |
| `slides`    | Marker                         | One chunk per slide                         | document + slide #     |
| `exam`      | Marker                         | One chunk per detected question number      | document + question #  |
| `youtube`   | Captions → Whisper fallback    | ~60 s windows with 10 s overlap             | video + mm:ss          |

## Citation contract

Claude is prompted to cite every claim with `[S#]` tags. The backend:

1. Feeds top-k retrieved chunks labeled `[S1]..[SN]` into the system prompt.
2. Parses `[S#]` tags from the response.
3. Resolves each tag to `{doc_id, chunk_id, page|start_sec/end_sec, title, kind}`.
4. Stores the structured citation list alongside the assistant message.

Unresolved tags are dropped silently; the frontend only renders resolvable citations.

## Roadmap

See [/memories/session/plan.md](.) — Phase 1 (foundation) is implemented; Phase 2 pipelines are in place but benefit from validation against real materials; streaming chat, problem-set mode UI, and cloud deploy (Railway + Supabase + Vercel) are next.



## Documentation

