import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from app.api.routers.videos import router as videos_router  # noqa: E402

app = FastAPI(
    title="AI Video Summarizer & RAG API",
    description=(
        "REST API for the existing video transcription, summarization, "
        "insight extraction and transcript-grounded question-answering pipeline."
    ),
    version="1.0.0",
)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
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
