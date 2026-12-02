"""Merge ranks, rather than adding incompatible cosine and BM25 scores."""


def reciprocal_rank_fusion(*rankings, k=60):
    merged = {}
    for ranking in rankings:
        seen = set()
        for rank, item in enumerate(ranking, 1):
            key = (item["document_id"], item["chunk"])
            if key in seen:
                continue
            seen.add(key)
            if key not in merged:
                merged[key] = {**item, "rrf_score": 0.0}
            current = merged[key]
            for score in ("semantic_score", "bm25_score"):
                if score in item:
                    current[score] = item[score]
            current["rrf_score"] += 1 / (k + rank)
            current["score"] = current["rrf_score"]
    return sorted(merged.values(), key=lambda item: item["rrf_score"], reverse=True)
