"""Score each question/passage pair locally, without a separate model server."""

import math

import streamlit as st

RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


@st.cache_resource
def reranker():
    from sentence_transformers import CrossEncoder
    import torch

    # shortcut: score the first 512 model tokens per pair; review long chunks separately.
    return CrossEncoder(RERANK_MODEL, device="cpu", max_length=512,
                        activation_fn=torch.nn.Identity(), trust_remote_code=False)


def rerank(query, candidates):
    if not candidates:
        return []
    scores = reranker().predict(
        [(query, item["text"]) for item in candidates],
        batch_size=4, show_progress_bar=False,
    )
    if len(scores) != len(candidates):
        raise ValueError("The reranker returned the wrong number of scores.")
    results = []
    for item, score in zip(candidates, scores):
        score = float(score)
        if not math.isfinite(score):
            raise ValueError("The reranker returned an invalid score.")
        results.append({**item, "rerank_score": score, "score": score})
    return sorted(results, key=lambda item: item["rerank_score"], reverse=True)
