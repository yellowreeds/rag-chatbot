"""Step 01: inspect dense and keyword results; answers still use dense search."""

from time import perf_counter

from bm25 import keyword_search
from indexing import load_index
from search import semantic_search

STAGE = 1
FINAL_LIMIT = 3
CANDIDATE_LIMIT = 8


def retrieve(query, messages=None):
    if not query.strip():
        raise ValueError("Enter a question to search.")
    started = perf_counter()
    index, documents = load_index()
    semantic = semantic_search(query, index, documents, CANDIDATE_LIMIT)
    keyword = keyword_search(query, index["records"], documents, CANDIDATE_LIMIT)
    selected = semantic[:FINAL_LIMIT]
    return selected, {
        "stage": STAGE, "original_query": query, "search_query": query,
        "semantic": semantic, "bm25": keyword, "selected": selected,
        "elapsed_seconds": round(perf_counter() - started, 3), "warnings": [],
    }
