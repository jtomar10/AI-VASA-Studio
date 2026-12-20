
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from typing import Any
import uuid

from app.services.job_store import job_store


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class VideoJob:
    video_id: str
    language: str
    status: str = "queued"
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    result: dict[str, Any] | None = None
    rag_chain: Any = None
    error: str | None = None


class JobManager:
    """Thread-safe video job manager backed by SQLite."""

    def __init__(self) -> None:
        self._jobs: dict[str, VideoJob] = {}
        self._lock = RLock()
        self._load_existing_jobs()

    def _load_existing_jobs(self) -> None:
        """Restore jobs and mark unfinished jobs as interrupted."""
        for record in job_store.get_all_jobs():
            status = record["status"]
            error = record["error"]

            if status in {"queued", "processing"}:
                status = "failed"
                error = "Processing was interrupted by a server restart."

            job = VideoJob(
                video_id=record["video_id"],
                language=record["language"],
                status=status,
                created_at=record["created_at"],
                updated_at=utc_now() if status == "failed" else record["updated_at"],
                result=record["result"],
                rag_chain=None,
                error=error,
            )

            self._jobs[job.video_id] = job

            if record["status"] in {"queued", "processing"}:
                job_store.save_job(job)

    def create(self, language: str) -> VideoJob:
        job = VideoJob(
            video_id=uuid.uuid4().hex,
            language=language,
        )

        with self._lock:
            job_store.save_job(job)
            self._jobs[job.video_id] = job

        return job

    def get(self, video_id: str) -> VideoJob | None:
        with self._lock:
            return self._jobs.get(video_id)

    def mark_processing(self, video_id: str) -> None:
        with self._lock:
            job = self._jobs[video_id]
            job.status = "processing"
            job.updated_at = utc_now()
            job_store.save_job(job)

    def mark_completed(
        self,
        video_id: str,
        pipeline_result: dict[str, Any],
    ) -> None:
        # LangChain objects are process-local and must not be serialized.
        rag_chain = pipeline_result.get("rag_chain")

        public_result = {
            key: value
            for key, value in pipeline_result.items()
            if key != "rag_chain"
        }

        with self._lock:
            job = self._jobs[video_id]
            job.result = public_result
            job.rag_chain = rag_chain
            job.status = "completed"
            job.updated_at = utc_now()
            job.error = None
            job_store.save_job(job)

    def mark_failed(self, video_id: str, error: str) -> None:
        with self._lock:
            job = self._jobs[video_id]
            job.status = "failed"
            job.error = error
            job.updated_at = utc_now()
            job_store.save_job(job)


job_manager = JobManager()
