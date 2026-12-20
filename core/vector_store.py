import os
import re

from langchain_community.vectorstores import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document


CHROMA_DIR = os.getenv("CHROMA_DIR", "vector_db")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")


def validate_collection_name(collection_name: str) -> str:
    """Validate Chroma's collection-name constraints."""
    if not collection_name:
        raise ValueError("A unique collection_name is required.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,61}[A-Za-z0-9]", collection_name):
        raise ValueError(
            "collection_name must be 3-63 characters, start/end with a letter or number, "
            "and contain only letters, numbers, '.', '_' or '-'."
        )
    return collection_name


def get_embeddings():
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs={"device": os.getenv("EMBEDDING_DEVICE", "cpu")},
        encode_kwargs={"normalize_embeddings": True},
    )


def build_vector_store(transcript: str, collection_name: str) -> Chroma:
    if not transcript or not transcript.strip():
        raise ValueError("Cannot build a vector store from an empty transcript.")

    collection_name = validate_collection_name(collection_name)
    print(f"Building vector store: {collection_name}")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=700,
        chunk_overlap=100,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_text(transcript)
    docs = [
        Document(
            page_content=chunk,
            metadata={"chunk_index": index, "collection_name": collection_name},
        )
        for index, chunk in enumerate(chunks)
    ]

    return Chroma.from_documents(
        documents=docs,
        embedding=get_embeddings(),
        collection_name=collection_name,
        persist_directory=CHROMA_DIR,
    )


def load_vector_store(collection_name: str) -> Chroma:
    collection_name = validate_collection_name(collection_name)
    return Chroma(
        collection_name=collection_name,
        embedding_function=get_embeddings(),
        persist_directory=CHROMA_DIR,
    )


def get_retriever(vector_store: Chroma, k: int = 6):
    return vector_store.as_retriever(
        search_type="mmr",
        search_kwargs={"k": k, "fetch_k": max(20, k * 3)},
    )
