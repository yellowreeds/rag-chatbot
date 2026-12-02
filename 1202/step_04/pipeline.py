"""Step 04: remove redundant evidence and fit the serialized answer budget."""

from time import perf_counter

from bm25 import keyword_search
from indexing import load_index
from fusion import reciprocal_rank_fusion
from reranking import rerank
from context_selection import select_context
from search import semantic_search

STAGE = 4
FINAL_LIMIT = 3
CANDIDATE_LIMIT = 8


def retrieve(query, messages=None):
    if not query.strip():
        raise ValueError("Enter a question to search.")
    started = perf_counter()
    index, documents = load_index()
    semantic = semantic_search(query, index, documents, CANDIDATE_LIMIT)
    keyword = keyword_search(query, index["records"], documents, CANDIDATE_LIMIT)
    hybrid = reciprocal_rank_fusion(semantic, keyword)[:CANDIDATE_LIMIT]
    reranked = rerank(query, hybrid)
    request = messages or [{"role": "system", "content": "Be helpful."}, {"role": "user", "content": query}]
    selected, removed = select_context(reranked, request)
    return selected, {
        "stage": STAGE, "original_query": query, "search_query": query,
        "semantic": semantic, "bm25": keyword, "hybrid": hybrid, "reranked": reranked, "removed": removed, "selected": selected,
        "elapsed_seconds": round(perf_counter() - started, 3), "warnings": [],
    }
