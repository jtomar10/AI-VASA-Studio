import asyncio
import logging
import os
import shutil
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from app.api.routers.videos import router as videos_router
from app.config import UPLOAD_DIR
from app.services.job_manager import job_manager
from core.vector_store import delete_all_video_collections, delete_vector_store

logger = logging.getLogger(__name__)


def cleanup_job(job) -> None:
    """Delete a job's Chroma collection and any remaining uploaded source."""
    result = job.result or {}
    collection_name = result.get("collection_name")

    if collection_name:
        try:
            delete_vector_store(collection_name)
            logger.info("Deleted Chroma collection for job %s", job.video_id)
        except Exception:
            logger.exception(
                "Could not delete Chroma collection for job %s",
                job.video_id,
            )

    if job.source_path:
        try:
            from pathlib import Path
            Path(job.source_path).unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Could not delete uploaded source for job %s",
                job.video_id,
            )


def cleanup_upload_directory() -> None:
    """Remove abandoned files from the app-managed upload directory."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    for item in UPLOAD_DIR.iterdir():
        try:
            if item.is_file() or item.is_symlink():
                item.unlink(missing_ok=True)
            elif item.is_dir():
                shutil.rmtree(item)
        except OSError:
            logger.exception("Could not remove abandoned upload: %s", item)


async def expiry_cleanup_loop() -> None:
    while True:
        await asyncio.sleep(60)

        try:
            expired_jobs = job_manager.take_expired()

            for job in expired_jobs:
                cleanup_job(job)

            if expired_jobs:
                logger.info("Cleaned up %d expired video job(s)", len(expired_jobs))

        except Exception:
            logger.exception("Periodic job cleanup failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # In-memory jobs are empty on every new process. Remove their old
    # persistent Chroma collections and abandoned uploaded files.
    try:
        deleted = delete_all_video_collections()
        logger.info("Startup cleanup removed %d old video collection(s)", deleted)
    except Exception:
        logger.exception("Startup Chroma cleanup failed")

    cleanup_upload_directory()

    cleanup_task = asyncio.create_task(expiry_cleanup_loop())

    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="AI Video Summarizer & RAG API",
    description=(
        "REST API for video transcription, summarization, "
        "insight extraction and transcript-grounded question-answering."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(videos_router)


@app.get("/", tags=["system"])
def root():
    return {
        "message": "AI Video Summarizer & RAG API",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["system"])
def health_check():
    return {"status": "healthy"}
