import logging
from pathlib import Path
from threading import Lock

from pipeline import run_pipeline
from app.services.job_manager import job_manager

logger = logging.getLogger(__name__)

# Keep expensive local transcription/embedding work sequential.
_PIPELINE_LOCK = Lock()


def process_video_job(video_id: str, source: str, language: str) -> None:
    try:
        with _PIPELINE_LOCK:
            job = job_manager.get(video_id)
            if job is None:
                logger.warning("Job %s no longer exists; skipping processing.", video_id)
                return

            if job.is_expired:
                job_manager.mark_failed(video_id, "Job expired before processing started.")
                return

            job_manager.mark_processing(video_id)
            result = run_pipeline(source=source, language=language)

        job_manager.mark_completed(video_id, result)
        logger.info("Video job %s completed", video_id)

    except Exception as exc:
        logger.exception("Video job %s failed", video_id)
        job_manager.mark_failed(video_id, str(exc))

    finally:
        job = job_manager.get(video_id)
        source_path = job.source_path if job else None

        if source_path:
            try:
                Path(source_path).unlink(missing_ok=True)
                logger.info("Removed uploaded source for job %s", video_id)
            except OSError:
                logger.exception("Could not remove uploaded source for job %s", video_id)
