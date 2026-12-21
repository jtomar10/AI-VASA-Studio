import tempfile
import uuid

from dotenv import load_dotenv

from utils.audio import process_input
from core.transcriber import transcribe_all
from core.summarizer import classify_content_type, summarize_video
from core.extractor import extract_video_insights
from core.rag_engine import build_rag_chain, ask_question

load_dotenv()


def run_pipeline(source: str, language: str = "english") -> dict:
    print("Starting AI Video Assistant")

    with tempfile.TemporaryDirectory(prefix="ai_vasa_") as work_dir:
        # 1. Acquire and split audio.
        chunks = process_input(source, work_dir)

        # 2. Transcribe audio.
        transcript = transcribe_all(chunks, language)

        if not transcript:
            raise RuntimeError(
                "Transcription returned no text. "
                "No summary or RAG index was created."
            )

        print(f"\nTranscript preview (first 300 characters):\n{transcript[:300]}")

        # 3. Classify the video's main content type.
        content_type = classify_content_type(transcript)
        print(f"\nDetected video category: {content_type}")

        # 4. Generate title and summary.
        video_analysis = summarize_video(transcript, content_type)

        # 5. Extract category-relevant insights.
        insights = extract_video_insights(transcript, content_type)

        # 6. Create an isolated persistent collection for this video.
        collection_name = f"video_{uuid.uuid4().hex}"

        rag_chain = build_rag_chain(
            transcript=transcript,
            content_type=content_type,
            collection_name=collection_name,
        )

        return {
            "title": video_analysis["title"],
            "content_type": content_type,
            "transcript": transcript,
            "summary": video_analysis["summary"],
            "insights": insights,
            "collection_name": collection_name,
            "rag_chain": rag_chain,
        }


if __name__ == "__main__":
    source = input("Enter YouTube URL or local file path: ").strip()
    language = input("Language (english/hinglish): ").strip().lower() or "english"

    if language not in {"english", "hinglish"}:
        raise ValueError("Choose either 'english' or 'hinglish'.")

    result = run_pipeline(source, language)

    print("\n" + "=" * 64)
    print(f"Title: {result['title']}")
    print(f"Category: {result['content_type']}")
    print(f"\nSummary:\n{result['summary']}")
    print(f"\nCategory-specific insights:\n{result['insights']}")
    print(f"\nVideo collection: {result['collection_name']}")
    print("=" * 64)

    print("\nChat with your video (type 'exit' to quit)\n")
    rag_chain = result["rag_chain"]

    while True:
        question = input("You: ").strip()

        if question.lower() in {"exit", "quit", "q"}:
            print("Goodbye!")
            break

        if not question:
            continue

        answer = ask_question(rag_chain, question)
        print(f"\nAssistant: {answer}\n")
