"""Show retrieval stages without treating different score scales as comparable."""

import streamlit as st


def show_trace(trace):
    st.write("Original question:", trace["original_query"])
    st.write("Search query:", trace["search_query"])
    st.caption(f"Retrieval: {trace['elapsed_seconds']:.3f} seconds. Scores are not probabilities of correctness.")
    for warning in trace.get("warnings", []):
        st.warning(warning)
    labels = {
        "semantic": "Semantic ranking · cosine similarity",
        "bm25": "Keyword ranking · BM25 score",
        "hybrid": "Merged ranking · reciprocal rank fusion",
        "reranked": "Reranked candidates · model logit",
        "removed": "Passages removed during context selection",
        "selected": "Selected evidence",
        "budget_skipped": "Passages skipped to fit the input budget",
    }
    for key, label in labels.items():
        if key not in trace:
            continue
        with st.expander(f"{label} ({len(trace[key])})", expanded=key == "selected"):
            for rank, item in enumerate(trace[key], 1):
                location = [item["name"]]
                if item.get("sheet"):
                    location.append(f"sheet {item['sheet']}")
                elif item.get("page") is not None:
                    location.append(f"page {item['page']}")
                location.append(f"chunk {item['chunk']}")
                st.markdown(f"**{rank}.** " + " · ".join(location))
                scores = {
                    k: round(item[k], 5) for k in
                    ("score", "semantic_score", "bm25_score", "rrf_score", "rerank_score")
                    if k in item
                }
                st.caption(str(scores))
                if item.get("reason"):
                    st.caption(item["reason"])
                st.text(item["text"])
