"""FastAPI entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from study_platform.api.routers import chat, jobs, library, upload

app = FastAPI(title="Study Platform API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router)
app.include_router(library.router)
app.include_router(jobs.router)
app.include_router(chat.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


def run() -> None:
    """Entry point for `study-api`."""
    import uvicorn

    uvicorn.run("study_platform.api.main:app", host="0.0.0.0", port=8000, reload=False)
