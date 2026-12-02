from concurrent.futures import ThreadPoolExecutor

from pinecone import Pinecone, DenseVectorQuery, TextQuery
from app.config import settings
from app.Rag.embedding import embed_query

pc = Pinecone(api_key=settings.PINECONE_API_KEY)
index = pc.Index(settings.PINECONE_INDEX_NAME)

NAMESPACE = "policypilot"
RERANK_MODEL = "bge-reranker-v2-m3"   # hosted by Pinecone; alternatives: "cohere-rerank-3.5", "pinecone-rerank-v0"
INCLUDE_FIELDS = ["chunk_text", "title", "page", "document_id"]


def reciprocal_rank_fusion(
    semantic_results,
    keyword_results,
    k=60
):
    scores = {}
    documents = {}

    result_lists = [
        semantic_results.matches,
        keyword_results.matches
    ]

    for result_list in result_lists:
        for rank, match in enumerate(result_list, start=1):
            doc_id = match.id

            scores[doc_id] = scores.get(doc_id, 0) + (
                1 / (k + rank)
            )

            documents[doc_id] = match

    ranked_results = sorted(
        documents.values(),
        key=lambda match: scores[match.id],
        reverse=True
    )

    return [
        {
            "id": match.id,
            "rrf_score": scores[match.id],
            "title": match.title,
            "page": match.page,
            "chunk_text": match.chunk_text,
            "document_id": match.document_id
        }
        for match in ranked_results
    ]


def rerank_results(query: str, results: list, top_k: int = 5):
    """Hosted cross-encoder reranking (no local model, low memory).
    Falls back to the RRF order if the API call fails, so a request never breaks."""
    if not results:
        return results

    try:
        res = pc.inference.rerank(
            model=RERANK_MODEL,
            query=query,
            documents=[
                {"id": r["id"], "chunk_text": r["chunk_text"]}
                for r in results
            ],
            rank_fields=["chunk_text"],
            top_n=top_k,
            return_documents=False,
            parameters={"truncate": "END"},
        )

        ranked = []
        for item in res.data:                 # already sorted best-first
            r = results[item.index]
            r["rerank_score"] = float(item.score)
            ranked.append(r)
        return ranked

    except Exception as e:
        print(f"Rerank failed, falling back to RRF order: {e}")
        return results[:top_k]


def semantic_search(query: str, top_k: int = 5):
    """Dense-only search (baseline for evaluation)."""
    query_vector = embed_query(query)

    res = index.documents.search(
        namespace=NAMESPACE,
        top_k=top_k,
        score_by=[DenseVectorQuery(field="embedding", values=query_vector)],
        include_fields=INCLUDE_FIELDS,
    )

    return [
        {
            "id": m.id,
            "title": m.title,
            "page": m.page,
            "chunk_text": m.chunk_text,
            "document_id": m.document_id,
        }
        for m in res.matches
    ]


def hybrid_search(
    query: str,
    top_k: int = 5,
    rerank: bool = True,
    candidate_k: int = 15,
):
    """Dense + keyword search -> RRF fusion -> optional hosted reranking.

    candidate_k = how many results each search fetches before fusion
    (kept at 15 to match the configuration that was evaluated).
    """
    query_vector = embed_query(query)

    def dense():
        return index.documents.search(
            namespace=NAMESPACE,
            top_k=candidate_k,
            score_by=[DenseVectorQuery(field="embedding", values=query_vector)],
            include_fields=INCLUDE_FIELDS,
        )

    def keyword():
        return index.documents.search(
            namespace=NAMESPACE,
            top_k=candidate_k,
            score_by=[TextQuery(query=query, fields=["chunk_text"])],
            include_fields=INCLUDE_FIELDS,
        )

    # 1 + 2. Run both searches in parallel (saves one network round trip)
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_dense = ex.submit(dense)
        f_keyword = ex.submit(keyword)
        semantic_results = f_dense.result()
        keyword_results = f_keyword.result()

    # 3. RRF fusion
    rrf_results = reciprocal_rank_fusion(semantic_results, keyword_results)

    # 4. Optional hosted reranking
    if rerank:
        return rerank_results(query, rrf_results, top_k=top_k)

    return rrf_results[:top_k]