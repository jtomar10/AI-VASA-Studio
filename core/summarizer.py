import os
import re


from langchain_openrouter import ChatOpenRouter
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_text_splitters import RecursiveCharacterTextSplitter


CONTENT_TYPES = {
    "educational", "tutorial", "meeting", "interview",
    "podcast", "lecture", "news", "general"
}


def get_llm():
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is missing from your .env file.")
    return ChatOpenRouter(
        api_key=api_key,
        model="nvidia/nemotron-3.5-super-vl:free",
        temperature=0
    )


def split_transcript(transcript: str) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=5000,
        chunk_overlap=250,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_text(transcript)


def classify_content_type(transcript: str) -> str:
    """Classify the transcript into one supported video category."""
    if not transcript or not transcript.strip():
        return "general"

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """Classify the video transcript into exactly ONE category:
            educational, tutorial, meeting, interview, podcast, lecture, news, general.

            educational = explains knowledge or concepts.
            tutorial = demonstrates how to do or build something.
            meeting = people discussing organizational/work matters.
            interview = interviewer asks questions to a guest.
            podcast = extended conversation or discussion.
            lecture = structured academic teaching.
            news = reports announcements, events or current developments.
            general = none of the above clearly fits.

            Choose the category that best describes the main purpose, not merely
            a word mentioned in the transcript. Return only the lowercase category.""",
        ),
        ("human", "Transcript sample:\n{text}"),
    ])

    result = (prompt | get_llm() | StrOutputParser()).invoke(
        {"text": transcript[:8000]}
    ).strip().lower()

    # Accept a category even if the model adds punctuation or a short prefix.
    match = re.search(r"\b(" + "|".join(sorted(CONTENT_TYPES)) + r")\b", result)
    return match.group(1) if match else "general"


def summarize_video(transcript: str, content_type: str) -> dict[str, str]:
    """Summarize a transcript and generate its title in one final LLM call."""
    if not transcript or not transcript.strip():
        raise ValueError("Cannot summarize an empty transcript.")

    llm = get_llm()
    chunks = split_transcript(transcript)

    map_prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """You summarize video transcript sections.
            Video category: {content_type}

            Extract the important information from this section only.
            Preserve names, dates, numbers, definitions, examples and caveats.
            Do not add facts, recommendations or conclusions not present in the text.
            Do not assume the content is a meeting. Use concise, structured notes.""",
        ),
        ("human", "Transcript section:\n{text}"),
    ])
    map_chain = map_prompt | llm | StrOutputParser()

    # One map call per transcript chunk. Larger chunks reduce calls for long videos.
    partial_summaries = [
        map_chain.invoke({"text": chunk, "content_type": content_type})
        for chunk in chunks
    ]

    combined_prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """You are an accurate AI video summarizer.
            Video category: {content_type}

            Combine the notes into one coherent summary. Remove repetition,
            retain important details and organize with useful headings/bullets.
            Adapt the structure to the category. Do not create meeting-only sections
            for non-meeting content. Do not add facts that are absent from the notes.

            Return exactly this format:
            TITLE: a specific title of no more than 8 words

            SUMMARY:
            the complete structured summary""",
        ),
        ("human", "Transcript notes:\n{text}"),
    ])

    combined = "\n\n".join(partial_summaries)
    result = (combined_prompt | llm | StrOutputParser()).invoke(
        {"text": combined, "content_type": content_type}
    ).strip()

    # Parse the title/summary format without spending another LLM call.
    title_match = re.search(r"(?im)^TITLE:\s*(.+?)\s*$", result)
    summary_match = re.search(r"(?is)^.*?SUMMARY:\s*(.*)$", result)

    title = title_match.group(1).strip().strip('"\'') if title_match else "Video Summary"
    summary = summary_match.group(1).strip() if summary_match else result

    return {"title": title, "summary": summary}
