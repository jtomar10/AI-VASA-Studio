from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from typing import Any
import hashlib
import secrets
import time


JOB_TTL_SECONDS = 2 * 60 * 60


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class VideoJob:
    video_id: str
    language: str
    access_token_hash: str
    created_at: str = field(default_factory=utc_now)
    created_monotonic: float = field(default_factory=time.monotonic)
    status: str = "queued"
    updated_at: str = field(default_factory=utc_now)
    result: dict[str, Any] | None = None
    rag_chain: Any = None
    error: str | None = None
    source_path: str | None = None

    @property
    def is_expired(self) -> bool:
        return time.monotonic() - self.created_monotonic >= JOB_TTL_SECONDS


class JobManager:
    """In-memory job manager. Jobs and credentials disappear on process restart."""

    def __init__(self) -> None:
        self._jobs: dict[str, VideoJob] = {}
        self._lock = RLock()

    def create(self, language: str) -> tuple[VideoJob, str]:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

        job = VideoJob(
            video_id=secrets.token_hex(16),
            language=language,
            access_token_hash=token_hash,
        )

        with self._lock:
            self._jobs[job.video_id] = job

        return job, raw_token

    def get(self, video_id: str) -> VideoJob | None:
        with self._lock:
            return self._jobs.get(video_id)

    def authorize(self, video_id: str, raw_token: str) -> VideoJob | None:
        if not raw_token:
            return None

        supplied_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

        with self._lock:
            job = self._jobs.get(video_id)
            if job is None or not secrets.compare_digest(
                job.access_token_hash, supplied_hash
            ):
                return None
            return job

    def mark_processing(self, video_id: str) -> None:
        with self._lock:
            job = self._jobs.get(video_id)
            if job is None:
                return
            job.status = "processing"
            job.updated_at = utc_now()

    def mark_completed(
        self,
        video_id: str,
        pipeline_result: dict[str, Any],
    ) -> None:
        rag_chain = pipeline_result.get("rag_chain")
        public_result = {
            key: value
            for key, value in pipeline_result.items()
            if key != "rag_chain"
        }

        with self._lock:
            job = self._jobs.get(video_id)
            if job is None:
                return
            job.result = public_result
            job.rag_chain = rag_chain
            job.status = "completed"
            job.updated_at = utc_now()
            job.error = None

    def mark_failed(self, video_id: str, error: str) -> None:
        with self._lock:
            job = self._jobs.get(video_id)
            if job is None:
                return
            job.status = "failed"
            job.error = error
            job.updated_at = utc_now()

    def set_source_path(self, video_id: str, source_path: str) -> None:
        with self._lock:
            job = self._jobs.get(video_id)
            if job is not None:
                job.source_path = source_path

    def remove(self, video_id: str) -> VideoJob | None:
        with self._lock:
            return self._jobs.pop(video_id, None)

    def take_expired(self) -> list[VideoJob]:
        """Remove expired terminal jobs and return them for external cleanup."""
        expired: list[VideoJob] = []

        with self._lock:
            for video_id, job in list(self._jobs.items()):
                if (
                    job.is_expired
                    and job.status not in {"queued", "processing"}
                ):
                    expired.append(self._jobs.pop(video_id))

        return expired

    def all_jobs(self) -> list[VideoJob]:
        with self._lock:
            return list(self._jobs.values())


job_manager = JobManager()
