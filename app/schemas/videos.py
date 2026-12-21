from typing import Literal, Optional

from pydantic import BaseModel, Field


Language = Literal["english", "hinglish"]


class VideoURLRequest(BaseModel):
    source: str = Field(..., min_length=8, max_length=2048)
    language: Language = "english"


class VideoAcceptedResponse(BaseModel):
    video_id: str
    access_token: str
    status: Literal["queued"]
    message: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)


class AskResponse(BaseModel):
    video_id: str
    question: str
    answer: str


class VideoStatusResponse(BaseModel):
    video_id: str
    status: Literal["queued", "processing", "completed", "failed"]
    language: Language
    created_at: str
    updated_at: str
    title: Optional[str] = None
    content_type: Optional[str] = None
    summary: Optional[str] = None
    insights: Optional[str] = None
    collection_name: Optional[str] = None
    error: Optional[str] = None


class TranscriptResponse(BaseModel):
    video_id: str
    transcript: str
