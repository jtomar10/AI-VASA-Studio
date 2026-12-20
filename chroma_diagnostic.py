
import tempfile
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma

print("STEP 1: Loading embedding model...", flush=True)

embeddings = HuggingFaceEmbeddings(
    model_name="all-MiniLM-L6-v2",
    model_kwargs={"device": "cpu"},
    encode_kwargs={"normalize_embeddings": True},
)

print("STEP 2: Embedding model loaded.", flush=True)

with tempfile.TemporaryDirectory() as temp_dir:
    print("STEP 3: Creating temporary ChromaDB...", flush=True)

    db = Chroma.from_texts(
        texts=["This is a short diagnostic transcript."],
        embedding=embeddings,
        collection_name="diagnostic_test",
        persist_directory=temp_dir,
    )

    print("STEP 4: ChromaDB created.", flush=True)

    results = db.similarity_search("diagnostic transcript", k=1)

    print("STEP 5: Search successful.", flush=True)
    print(results[0].page_content)

print("DIAGNOSTIC COMPLETED.")
