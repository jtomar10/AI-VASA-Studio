from pathlib import Path
from urllib.parse import urlsplit
import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
    status,
)

from app.config import ALLOWED_MEDIA_EXTENSIONS, MAX_UPLOAD_BYTES, UPLOAD_DIR
from app.schemas.videos import (
    AskRequest,
    AskResponse,
    TranscriptResponse,
    VideoAcceptedResponse,
    VideoStatusResponse,
    VideoURLRequest,
)
from app.services.job_manager import VideoJob, job_manager
from app.services.video_service import process_video_job

router = APIRouter(prefix="/api/v1/videos", tags=["videos"])

ALLOWED_VIDEO_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtube-nocookie.com",
}


def _get_authorized_job(
    video_id: str,
    authorization: str | None,
) -> VideoJob:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="A valid Bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization[7:].strip()
    job = job_manager.authorize(video_id, token)

    if job is None:
        raise HTTPException(status_code=404, detail="Video job not found.")

    if job.is_expired and job.status not in {"queued", "processing"}:
        raise HTTPException(status_code=404, detail="Video job has expired.")

    return job


def _require_completed(job: VideoJob) -> dict:
    if job.status == "failed":
        raise HTTPException(
            status_code=409,
            detail=f"Video processing failed: {job.error}",
        )

    if job.status != "completed" or job.result is None:
        raise HTTPException(
            status_code=409,
            detail="Video is not ready yet. Check its status.",
        )

    return job.result


def _validate_http_url(source: str) -> str:
    cleaned = source.strip()
    parsed = urlsplit(cleaned)

    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.hostname.lower() not in ALLOWED_VIDEO_HOSTS
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Only supported YouTube URLs are accepted. "
                "Use the upload endpoint for local media."
            ),
        )

    return cleaned


@router.post(
    "",
    response_model=VideoAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start processing a YouTube video URL",
)
def create_video(
    payload: VideoURLRequest,
    background_tasks: BackgroundTasks,
):
    source = _validate_http_url(payload.source)
    job, access_token = job_manager.create(language=payload.language)

    background_tasks.add_task(
        process_video_job,
        job.video_id,
        source,
        payload.language,
    )

    return VideoAcceptedResponse(
        video_id=job.video_id,
        access_token=access_token,
        status="queued",
        message="Video processing has been queued.",
    )


@router.post(
    "/upload",
    response_model=VideoAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload an audio/video file for processing",
)
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    language: str = Form("english"),
):
    if language not in {"english", "hinglish"}:
        raise HTTPException(
            status_code=422,
            detail="language must be 'english' or 'hinglish'.",
        )

    suffix = Path(file.filename or "").suffix.lower()

    if suffix not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=(
                "Unsupported file extension. Allowed: "
                f"{', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}"
            ),
        )

    destination = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    total_bytes = 0

    try:
        with destination.open("wb") as output_file:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break

                total_bytes += len(chunk)

                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"Upload exceeds the "
                            f"{MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit."
                        ),
                    )

                output_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty.",
            )

    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    job, access_token = job_manager.create(language=language)
    job_manager.set_source_path(job.video_id, str(destination))

    background_tasks.add_task(
        process_video_job,
        job.video_id,
        str(destination),
        language,
    )

    return VideoAcceptedResponse(
        video_id=job.video_id,
        access_token=access_token,
        status="queued",
        message="Uploaded file saved; processing has been queued.",
    )


@router.get("/{video_id}", response_model=VideoStatusResponse)
def get_video_status(
    video_id: str,
    authorization: str | None = Header(default=None),
):
    job = _get_authorized_job(video_id, authorization)
    result = job.result or {}

    return VideoStatusResponse(
        video_id=job.video_id,
        status=job.status,
        language=job.language,
        created_at=job.created_at,
        updated_at=job.updated_at,
        title=result.get("title"),
        content_type=result.get("content_type"),
        summary=result.get("summary"),
        insights=result.get("insights"),
        collection_name=result.get("collection_name"),
        error=job.error,
    )


@router.get("/{video_id}/transcript", response_model=TranscriptResponse)
def get_transcript(
    video_id: str,
    authorization: str | None = Header(default=None),
):
    job = _get_authorized_job(video_id, authorization)
    result = _require_completed(job)

    return TranscriptResponse(
        video_id=video_id,
        transcript=result.get("transcript", ""),
    )


@router.get("/{video_id}/summary")
def get_summary(
    video_id: str,
    authorization: str | None = Header(default=None),
):
    job = _get_authorized_job(video_id, authorization)
    result = _require_completed(job)

    return {
        "video_id": video_id,
        "title": result.get("title"),
        "content_type": result.get("content_type"),
        "summary": result.get("summary"),
    }


@router.get("/{video_id}/insights")
def get_insights(
    video_id: str,
    authorization: str | None = Header(default=None),
):
    job = _get_authorized_job(video_id, authorization)
    result = _require_completed(job)

    return {
        "video_id": video_id,
        "insights": result.get("insights"),
    }


@router.post("/{video_id}/ask", response_model=AskResponse)
def ask_video_question(
    video_id: str,
    payload: AskRequest,
    authorization: str | None = Header(default=None),
):
    job = _get_authorized_job(video_id, authorization)
    _require_completed(job)

    if job.rag_chain is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "The RAG session is unavailable. "
                "This job may have been interrupted or expired."
            ),
        )

    try:
        answer = job.rag_chain.invoke(payload.question.strip())
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Unable to query this video's RAG session.",
        ) from exc

    return AskResponse(
        video_id=video_id,
        question=payload.question.strip(),
        answer=str(answer),
    )
