import json
import uuid
import numpy as np
import redis

from app.config import settings
from app.Rag.embedding import embed_query


class SemanticCache:

    def __init__(self):
        redis_url = settings.REDIS_URL
        if "upstash.io" in redis_url and redis_url.startswith("redis://"):
            redis_url = redis_url.replace("redis://", "rediss://", 1)

        self.redis = redis.Redis.from_url(
            redis_url,
            decode_responses=False,
            health_check_interval=30,
            socket_keepalive=True,
            retry_on_timeout=True,
        )
        self.index_name = "semantic_cache_idx"
        self.dimension = 1024

    def create_index(self):
        """No-op for Upstash Redis compatibility (no RediSearch FT.* index needed)."""
        return

    def get_embedding(self, question: str) -> np.ndarray:
        vector = embed_query(question)
        vec = np.asarray(vector, dtype=np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return vec

    def get_cached_answer(self, question: str):
        query_vec = self.get_embedding(question)

        keys = list(self.redis.scan_iter(match="cache:*"))
        if not keys:
            return None

        raw_entries = self.redis.mget(keys)

        best_similarity = -1.0
        best_entry = None

        for raw in raw_entries:
            if not raw:
                continue
            try:
                entry = json.loads(raw.decode("utf-8"))
                cached_vec = np.asarray(entry["embedding"], dtype=np.float32)
                norm = np.linalg.norm(cached_vec)
                if norm > 0:
                    cached_vec = cached_vec / norm
                similarity = float(np.dot(query_vec, cached_vec))
                if similarity > best_similarity:
                    best_similarity = similarity
                    best_entry = entry
            except Exception:
                continue

        if best_entry is None:
            return None

        print("Similarity score:", best_similarity)
        print("Required threshold:", settings.REDIS_CACHE_THRESHOLD)

        if best_similarity < settings.REDIS_CACHE_THRESHOLD:
            return None

        return {
            "answer": best_entry["answer"],
            "citations": best_entry["citations"],
            "context": best_entry["context"],
            "similarity": best_similarity,
        }

    def store_answer(self, question, answer, citations, context):
        vector = self.get_embedding(question)
        cache_id = str(uuid.uuid4())

        payload = json.dumps({
            "question": question,
            "answer": answer,
            "citations": citations,
            "context": context,
            "embedding": vector.tolist(),
        })

        self.redis.set(
            f"cache:{cache_id}",
            payload,
            ex=settings.REDIS_CACHE_TTL,
        )

    def invalidate_all_cache(self):
        deleted = 0
        for key in self.redis.scan_iter(match="cache:*"):
            self.redis.delete(key)
            deleted += 1

        print(f"Invalidated all cache entries: {deleted}")
        return deleted

    def invalidate_document_cache(self, document_id):
        deleted = 0
        for key in self.redis.scan_iter(match="cache:*"):
            raw = self.redis.get(key)
            if not raw:
                continue
            try:
                entry = json.loads(raw.decode("utf-8"))
                context = entry.get("context", [])
            except Exception:
                continue

            if any(
                str(item.get("document_id")) == str(document_id)
                for item in context
            ):
                self.redis.delete(key)
                deleted += 1

        print(f"Invalidated {deleted} entries for document {document_id}")
        return deleted


semantic_cache = SemanticCache()
