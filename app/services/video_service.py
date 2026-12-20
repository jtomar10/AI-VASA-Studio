import logging
from threading import Lock

from pipeline import run_pipeline
from app.services.job_manager import job_manager

logger = logging.getLogger(__name__)

# Keep expensive local transcription/embedding work sequential on a
# single-machine deployment and avoid overlapping model loads.
_PIPELINE_LOCK = Lock()


def process_video_job(video_id: str, source: str, language: str) -> None:
    try:
        with _PIPELINE_LOCK:
            job_manager.mark_processing(video_id)
            result = run_pipeline(source=source, language=language)
        job_manager.mark_completed(video_id, result)
        logger.info("Video job %s completed", video_id)
    except Exception as exc:
        logger.exception("Video job %s failed", video_id)
        job_manager.mark_failed(video_id, str(exc))
