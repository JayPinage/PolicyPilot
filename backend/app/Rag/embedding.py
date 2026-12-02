
import os
import requests

from langfuse import observe


JINA_API_KEY = os.getenv("JINA_API_KEY")

JINA_URL = "https://api.jina.ai/v1/embeddings"

MODEL_NAME = "jina-embeddings-v5-text-small"

EMBEDDING_DIMENSIONS = 1024


def generate_embeddings(texts, task):

    if not JINA_API_KEY:
        raise ValueError("JINA_API_KEY is missing")

    all_embeddings = []

    batch_size = 64

    for i in range(0, len(texts), batch_size):

        batch = texts[i:i + batch_size]

        response = requests.post(
            JINA_URL,
            headers={
                "Authorization": f"Bearer {JINA_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": MODEL_NAME,
                "input": batch,
                "task": task,
                "dimensions": EMBEDDING_DIMENSIONS,
                "normalized": True
            },
            timeout=60
        )

        response.raise_for_status()

        result = response.json()

        data = sorted(
            result["data"],
            key=lambda item: item["index"]
        )

        all_embeddings.extend(
            item["embedding"] for item in data
        )

    return all_embeddings


# ==========================================
# DOCUMENT EMBEDDINGS
# ==========================================

@observe(
    name="document-embedding",
    as_type="embedding"
)
def embed_documents(chunks):

    texts = [
        chunk.page_content
        for chunk in chunks
    ]

    vectors = generate_embeddings(
        texts,
        task="retrieval.passage"
    )

    records = []

    for chunk, vector in zip(chunks, vectors):

        metadata = chunk.metadata

        page = metadata.get("page")

        records.append({
            "_id": metadata["chunk_id"],
            "embedding": vector,
            "chunk_text": chunk.page_content,
            "title": os.path.basename(
                metadata.get("source", "Unknown")
            ),
            "page": page + 1 if page is not None else 0,
            "document_id": metadata.get(
                "document_id", "unknown"
            ),
        })

    return records


# ==========================================
# QUERY EMBEDDINGS
# ==========================================

@observe(
    name="query-embedding",
    as_type="embedding"
)
def embed_query(query: str):

    vector = generate_embeddings(
        [query],
        task="retrieval.query"
    )

    return vector[0]
