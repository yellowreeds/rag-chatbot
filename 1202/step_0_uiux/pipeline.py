"""Step 00: the unchanged November 25 semantic search."""

from time import perf_counter

from search import search

STAGE = 0
FINAL_LIMIT = 3


def retrieve(query, messages=None):
    started = perf_counter()
    results = search(query, limit=FINAL_LIMIT)
    results = [{k: v for k, v in item.items() if k != "embedding"} for item in results]
    return results, {
        "stage": STAGE, "original_query": query, "search_query": query,
        "semantic": results, "selected": results,
        "elapsed_seconds": round(perf_counter() - started, 3),
        "warnings": [],
    }
