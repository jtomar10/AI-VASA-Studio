from pathlib import Path

import yt_dlp
from pydub import AudioSegment


def download_youtube_audio(url: str, work_dir: str) -> str:
    work_path = Path(work_dir)
    work_path.mkdir(parents=True, exist_ok=True)

    output_template = str(work_path / "%(id)s.%(ext)s")

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": output_template,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
                "preferredquality": "192",
            }
        ],
        "quiet": True,
        "no_warnings": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        prepared_path = Path(ydl.prepare_filename(info))
        wav_path = prepared_path.with_suffix(".wav")

    if not wav_path.exists():
        raise FileNotFoundError(
            f"YouTube audio conversion did not produce the expected file: {wav_path}"
        )

    return str(wav_path)


def convert_to_wav(input_path: str, work_dir: str) -> str:
    """Convert audio/video to mono 16 kHz WAV inside the temporary job directory."""
    source = Path(input_path)
    destination = Path(work_dir) / f"{source.stem}_converted.wav"

    audio = AudioSegment.from_file(str(source))
    audio = audio.set_channels(1).set_frame_rate(16000)
    audio.export(str(destination), format="wav")

    return str(destination)


def chunk_audio(wav_path: str, chunk_minutes: int = 10) -> list[str]:
    audio = AudioSegment.from_wav(wav_path)
    chunk_ms = chunk_minutes * 60 * 1000
    chunks: list[str] = []

    for index, start in enumerate(range(0, len(audio), chunk_ms)):
        chunk = audio[start:start + chunk_ms]
        chunk_path = f"{wav_path}_chunk_{index}.wav"
        chunk.export(chunk_path, format="wav")
        chunks.append(chunk_path)

    return chunks


def process_input(source: str, work_dir: str) -> list[str]:
    Path(work_dir).mkdir(parents=True, exist_ok=True)

    if source.startswith(("http://", "https://")):
        print("Detected YouTube URL. Downloading audio...")
        wav_path = download_youtube_audio(source, work_dir)
    else:
        print("Detected local file. Converting to WAV...")
        wav_path = convert_to_wav(source, work_dir)

    print("Chunking audio...")
    chunks = chunk_audio(wav_path)

    print(f"Audio ready — {len(chunks)} chunk(s) created.")
    return chunks
