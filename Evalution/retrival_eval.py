"""
Retrieval-only evaluation (no LLM calls): Hit@1/3/5 and MRR per retrieval config.
Ground truth = source_page in the dataset. Run from the project root.
"""
import json
import re

from pathlib import Path as PyPath
import time

import pandas as pd

from app.Rag.retrival import semantic_search, hybrid_search

BASE_DIR = PyPath(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "eval_dataset.json"
K = 5
PAGE_OFFSET = 1   # Pinecone stored page = 1-indexed PDF page + 1 (e.g. printed p.35 -> stored 36.0)

SOURCE_MAP = {
    "DEF_HR_Policy_Manual_v2.pdf": "manual_48622_1. HR Policy Manual.pdf",
    "Amherst_Employee_Travel_Meals_and_Entertainment_Reimbursement_Policy.pdf": "Travel_Policy.pdf",
    "UTEP_Information_Resources_Use_and_Security_Policy.pdf": "security policies.pdf",
}

CONFIGS = {
    "semantic":          lambda q: semantic_search(q, top_k=K),
    "hybrid_rrf":        lambda q: hybrid_search(q, top_k=K, rerank=False),
    "hybrid_rrf_rerank": lambda q: hybrid_search(q, top_k=K, rerank=True),
}


def gold_pages(source_page) -> set[int]:
    """'23-24' -> {23,24}; '37-38, 114-115' -> {37,38,114,115}; 'HR-IX.C' / None -> empty."""
    if source_page is None:
        return set()
    pages = set()
    for part in str(source_page).split(","):
        m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", part)
        if m:
            pages.update(range(int(m[1]), int(m[2]) + 1))
        elif re.fullmatch(r"\s*\d+\s*", part):
            pages.add(int(part))
    return pages


def to_int(p):
    try:
        return int(float(p)) - PAGE_OFFSET
    except (TypeError, ValueError):
        return None


def score(results: list, gold: set, expected_title: str | None) -> dict:
    rank = next(
        (
            i for i, r in enumerate(results, 1)
            if to_int(r.get("page")) in gold
            and (not expected_title or r.get("title") == expected_title)
        ),
        None,
    )
    return {
        "hit@1": int(rank is not None and rank <= 1),
        "hit@3": int(rank is not None and rank <= 3),
        "hit@5": int(rank is not None and rank <= 5),
        "mrr": 1 / rank if rank else 0.0,
    }




def main():
    data = json.load(open(DATASET_PATH, encoding="utf-8"))
    items = [d for d in data if d["question_type"] != "unanswerable" and gold_pages(d["source_page"])]
    print(f"Evaluating {len(items)} questions with page ground truth")

    rows = []
    for name, search in CONFIGS.items():
        for d in items:
            results = search(d["question"])
            pages = [to_int(r["page"]) for r in results]
            expected_title = SOURCE_MAP.get(d.get("expected_source"))
            gold = gold_pages(d["source_page"])
            rows.append({
                "config": name, "id": d["id"], "category": d["category"],
                "difficulty": d["difficulty"], "gold": sorted(gold),
                "retrieved_pages": pages, **score(results, gold, expected_title),
            })
        print(f"{name} done", flush=True)


    df = pd.DataFrame(rows)
    df.to_csv("retrieval_eval_per_question.csv", index=False)

    metrics = ["hit@1", "hit@3", "hit@5", "mrr"]
    print("\n=== OVERALL ===")
    print(df.groupby("config")[metrics].mean().round(3).to_string())
    print("\n=== BY CATEGORY (hit@5) ===")
    print(df.pivot_table(index="category", columns="config", values="hit@5").round(2).to_string())
    print("\n=== BY DIFFICULTY (hit@5) ===")
    print(df.pivot_table(index="difficulty", columns="config", values="hit@5").round(2).to_string())


if __name__ == "__main__":
    main() 