import os

from langchain_mistralai import ChatMistralAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser


CATEGORY_GUIDANCE = {
    "educational": "Extract key concepts, definitions, explanations, examples and learning takeaways. Do not invent homework or action items.",
    "lecture": "Extract lecture topics, concepts, definitions, formulas (if stated), examples and exam-relevant takeaways. Do not invent assignments.",
    "tutorial": "Extract the goal, tools/materials mentioned, prerequisites, ordered procedure, commands/code concepts and cautions. Do not invent steps.",
    "meeting": "Extract discussion points, explicit decisions, action items with owners/deadlines only when stated, and unresolved questions. Do not infer owners or deadlines.",
    "interview": "Extract the questions asked, the answers given, important skills/experiences and key insights. Do not invent answers.",
    "podcast": "Extract the main topics, speakers' viewpoints, supporting examples and key takeaways. Attribute opinions where possible.",
    "news": "Extract reported events/announcements, dates, organizations/people involved, affected groups and explicitly stated next steps. Do not add external facts.",
    "general": "Extract the central ideas, important facts, examples and useful takeaways. Avoid forcing meeting-specific sections.",
}


def get_llm():
    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        raise RuntimeError("MISTRAL_API_KEY is missing from your .env file.")
    return ChatMistralAI(
        model=os.getenv("MISTRAL_MODEL", "ministral-3b-latest"),
        mistral_api_key=api_key,
        temperature=0.2,
    )


def extract_video_insights(transcript: str, content_type: str = "general") -> str:
    """Generate category-relevant insights in one LLM call."""
    if not transcript or not transcript.strip():
        return "No transcript content available."

    guidance = CATEGORY_GUIDANCE.get(content_type, CATEGORY_GUIDANCE["general"])
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """You extract useful information from video transcripts.
            Category: {content_type}
            Extraction focus: {guidance}

            Use only the transcript. If a detail is not stated, write 'Not specified'
            or omit that field. Never fabricate action items, decisions, deadlines,
            owners, questions, dates or facts. Use clear headings and concise bullets.
            Return only the extracted insights.""",
        ),
        ("human", "Transcript:\n{text}"),
    ])

    chain = prompt | get_llm() | StrOutputParser()
    return chain.invoke({
        "text": transcript,
        "content_type": content_type,
        "guidance": guidance,
    }).strip()
