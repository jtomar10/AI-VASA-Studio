import os

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough, RunnableLambda

from core.vector_store import build_vector_store, load_vector_store, get_retriever


def get_llm():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is missing from your .env file.")
    return ChatGroq(
        model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        api_key=api_key,
        temperature=0.1,
    )


def format_docs(docs):
    return "\n\n".join(
        f"[Transcript chunk {doc.metadata.get('chunk_index', 'unknown')}]\n{doc.page_content}"
        for doc in docs
    )


def create_rag_prompt():
    return ChatPromptTemplate.from_messages([
        (
            "system",
            """You are an evidence-grounded assistant for a video transcript.

            Video category: {content_type}

            Answer the user's question using only the retrieved transcript context.
            Requirements:
            - Answer the exact question asked; do not broaden it.
            - Do not add outside knowledge or invent missing details.
            - Do not generalize from a broad introduction to every specific announcement.
            - Distinguish what the speaker explicitly says from an inference.
            - If the context is insufficient, say that the video does not specify it.
            - Preserve exact names, dates, numbers and qualifications when available.
            - Be concise, but include enough context to avoid ambiguity.
            - Respond in the language/style requested by the user; otherwise use clear English.

            Retrieved transcript context:
            {context}""",
        ),
        ("human", "{question}"),
    ])


def _make_chain(vector_store, content_type: str):
    retriever = get_retriever(vector_store, k=6)
    prompt = create_rag_prompt()
    return (
        {
            "context": retriever | RunnableLambda(format_docs),
            "question": RunnablePassthrough(),
            "content_type": lambda _: content_type,
        }
        | prompt
        | get_llm()
        | StrOutputParser()
    )


def build_rag_chain(
    transcript: str,
    content_type: str = "general",
    collection_name: str | None = None,
):
    if not collection_name:
        raise ValueError("Pass a unique collection_name for this video's vector store.")
    vector_store = build_vector_store(transcript, collection_name)
    return _make_chain(vector_store, content_type)


def load_rag_chain(collection_name: str, content_type: str = "general"):
    """Load a specific video's collection; never use an implicit shared collection."""
    vector_store = load_vector_store(collection_name)
    return _make_chain(vector_store, content_type)


def ask_question(rag_chain, question: str) -> str:
    if not question or not question.strip():
        return "Please enter a question."
    answer = rag_chain.invoke(question.strip())
    print(f"Answer: {answer}")
    return answer
