import os
from pathlib import Path

import requests
import whisper
from dotenv import load_dotenv
from pydub import AudioSegment

load_dotenv()

# Sarvam's synchronous STT-translate endpoint accepts audio pieces up to 30 seconds.
SARVAM_PIECE_SECONDS = 25
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
SARVAM_API_KEY = os.getenv("SARVAM_API_KEY")
SARVAM_STT_TRANSLATE_URL = "https://api.sarvam.ai/speech-to-text-translate"
SARVAM_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v2.5")

_whisper_model = None


def load_model():
    global _whisper_model
    if _whisper_model is None:
        print(f"Loading Whisper model: {WHISPER_MODEL} ...")
        _whisper_model = whisper.load_model(WHISPER_MODEL)
        print("Whisper model loaded.")
    return _whisper_model


def transcribe_chunk_whisper(chunk_path: str) -> str:
    result = load_model().transcribe(chunk_path, task="transcribe")
    return result.get("text", "").strip()


def _send_to_sarvam(piece_path: str) -> str:
    if not SARVAM_API_KEY:
        raise RuntimeError("SARVAM_API_KEY is not set in your environment or .env file.")

    headers = {"api-subscription-key": SARVAM_API_KEY}
    with open(piece_path, "rb") as audio_file:
        files = {"file": (os.path.basename(piece_path), audio_file, "audio/wav")}
        data = {"model": SARVAM_MODEL, "with_diarization": "false"}
        response = requests.post(
            SARVAM_STT_TRANSLATE_URL,
            headers=headers,
            files=files,
            data=data,
            timeout=120,
        )

    if not response.ok:
        raise RuntimeError(
            f"Sarvam API returned {response.status_code}: {response.text[:1000]}"
        )
    return response.json().get("transcript", "").strip()


def transcribe_chunk_sarvam(chunk_path: str) -> str:
    if not SARVAM_API_KEY:
        raise RuntimeError("SARVAM_API_KEY is not set in your environment or .env file.")

    audio = AudioSegment.from_file(chunk_path)
    piece_ms = SARVAM_PIECE_SECONDS * 1000
    transcripts = []
    total_pieces = (len(audio) + piece_ms - 1) // piece_ms

    for index, start in enumerate(range(0, len(audio), piece_ms)):
        piece = audio[start:start + piece_ms]
        piece_path = f"{chunk_path}_sarvam_{index}.wav"
        try:
            piece.export(piece_path, format="wav")
            print(f"  → Sarvam piece {index + 1}/{total_pieces} ...")
            text = _send_to_sarvam(piece_path)
            if text:
                transcripts.append(text)
        finally:
            if os.path.exists(piece_path):
                os.remove(piece_path)

    return " ".join(transcripts).strip()


def transcribe_chunk(chunk_path: str, language: str = "english") -> str:
    language = language.lower().strip()
    if language == "hinglish":
        # Sarvam STT-translate returns an English translation of the speech.
        return transcribe_chunk_sarvam(chunk_path)
    if language == "english":
        return transcribe_chunk_whisper(chunk_path)
    raise ValueError("language must be either 'english' or 'hinglish'.")


def transcribe_all(chunks: list[str], language: str = "english") -> str:
    if not chunks:
        raise ValueError("No audio chunks were supplied for transcription.")

    engine = "Sarvam AI (English translation)" if language.lower() == "hinglish" else "Whisper"
    print(f"Using {engine} for transcription.")

    full_transcript = []
    for index, chunk in enumerate(chunks):
        print(f"Transcribing chunk {index + 1}/{len(chunks)}...")
        text = transcribe_chunk(chunk, language=language)
        if text:
            full_transcript.append(text)

    print("Transcription complete.")
    return " ".join(full_transcript).strip()
