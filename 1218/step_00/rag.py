"""Use the exact evidence selected by the retrieval pipeline."""

import streamlit as st

from context_selection import INPUT_BUDGET as RAG_INPUT_BUDGET, build_request
from llm import ask_ollama
from memory import estimate_tokens
from pipeline import retrieve


def answer_from_documents(request, prompt):
    matches, trace = retrieve(prompt, request)
    grounded_request, sources = build_request(request, matches)
    if estimate_tokens(grounded_request) > RAG_INPUT_BUDGET:
        raise ValueError("The answer request exceeds its input budget.")
    trace["selected"] = sources
    trace["answer_input_tokens"] = estimate_tokens(grounded_request)
    st.session_state["retrieval_trace"] = trace
    if not sources:
        return "No supporting passages were found. / 관련 근거를 찾지 못했습니다.", grounded_request, []
    answer = ask_ollama(grounded_request, {"num_ctx": 4096, "num_predict": 256, "temperature": 0}, retry_tokens=512)
    return answer, grounded_request, sources
