"""Repeat fixed questions and retain the Step 00 evidence and answers."""

import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

import streamlit as st

from indexing import EMBED_MODEL, load_index
from inspection import show_trace
from llm import MODEL
from pipeline import STAGE
from rag import answer_from_documents
from evaluation_checks import assess

BASE = Path(__file__).resolve().parent


def evidence_rank(sources, expected):
    if not expected:
        return None
    for rank, source in enumerate(sources, 1):
        if any(
            source["name"] == item["document"]
            and item["text"].casefold() in source["text"].casefold()
            for item in expected
        ):
            return rank
    return None


def run_cases(cases):
    index, documents = load_index()
    signature = {
        "document_fingerprint": index["fingerprint"], "embedding_model": EMBED_MODEL,
        "answer_model": MODEL, "source_names": {key: value["name"] for key, value in documents.items()},
        "questions_sha256": hashlib.sha256(json.dumps(cases, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
    }
    rows = []
    for case in cases:
        request = [{"role": "system", "content": "Be helpful and concise."},
                   *case.get("history", []), {"role": "user", "content": case["question"]}]
        started = perf_counter()
        st.session_state.pop("retrieval_trace", None)
        try:
            answer, sent, sources = answer_from_documents(request, case["question"])
            trace = st.session_state.get("retrieval_trace")
            if trace is None:
                raise ValueError("The RAG/evaluation overlay is incomplete. Copy the overlay rag.py, pipeline.py and evaluation.py together, then restart Streamlit.")
            rank = evidence_rank(sources, case.get("expected", []))
            capability = {
                "Keyword retrieval": "bm25" in trace,
                "Hybrid retrieval": "hybrid" in trace,
                "Reranking": "reranked" in trace,
                "Duplicate filtering": "removed" in trace,
                "Follow-up rewriting": STAGE >= 5,
            }
            rows.append({
                "checks": assess(case, answer, sources, trace, rank),
                "capabilities": capability,
                "Evidence result": ("PASS" if rank else "NOT FOUND") if case.get("expected") else "MANUAL REVIEW",
                "id": case["id"], "question": case["question"], "answer": answer,
                "sources": sources, "request": sent,
                "expected_evidence_rank": evidence_rank(sources, case.get("expected", [])),
                "manual_check": case["manual_check"],
                "trace": dict(trace),
                "seconds": round(perf_counter() - started, 3),
            })
        except Exception as error:
            rows.append({"id": case["id"], "question": case["question"], "error": str(error)})
    final_index, final_documents = load_index()
    if (final_index["fingerprint"] != index["fingerprint"]
            or {key: value["name"] for key, value in final_documents.items()} != signature["source_names"]):
        raise ValueError("Documents changed during evaluation. Run again with unchanged documents.")
    return {"report_version": 2, "stage": STAGE, "signature": signature, "results": rows}


def save_report(report):
    folder = BASE / "data" / "evaluations"
    folder.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False)
    temporary = Path(file.name)
    try:
        with file:
            json.dump(report, file, indent=2, ensure_ascii=False, allow_nan=False)
        temporary.replace(folder / f"step_{STAGE:02}.json")
    finally:
        temporary.unlink(missing_ok=True)


def evaluation_page():
    st.title("Before / after · the same questions")
    st.write("Keep the documents, chunks, models, and test questions unchanged. Run Step 00 first, then repeat after each improvement.")
    st.caption("Evidence rank checks an expected passage; it does not grade factual correctness. Review answers, citations, refusals, and speed yourself.")
    cases = json.loads((BASE / "demo" / "questions.json").read_text(encoding="utf-8"))
    with st.expander("Fixed questions and expected evidence"):
        st.json(cases)
    saved = BASE / "data" / "evaluations" / f"step_{STAGE:02}.json"
    if st.button(f"Run fixed tests · Step {STAGE:02}", type="primary"):
        try:
            with st.spinner("Running all questions with real local models…"):
                report = run_cases(cases)
                save_report(report)
        except Exception as error:
            st.error(f"Evaluation failed: {error}")
    if not saved.exists():
        return
    report = json.loads(saved.read_text(encoding="utf-8"))
    baseline_file = saved.with_name("step_00.json")
    baseline = json.loads(baseline_file.read_text(encoding="utf-8")) if baseline_file.exists() else None
    if baseline is None:
        st.warning("No Step 00 report exists in this working folder. Run the baseline first for a before/after comparison.")
    elif baseline["signature"] != report["signature"]:
        st.warning("The documents, models, or questions differ from the baseline. These reports are not a controlled comparison.")
        baseline = None
    before = {row["id"]: row for row in baseline["results"]} if baseline else {}
    summary = []
    for row in report["results"]:
        old = before.get(row["id"], {})
        summary.append({
            "Test": row["id"], "Baseline evidence rank": old.get("expected_evidence_rank"),
            "Current evidence rank": row.get("expected_evidence_rank"),
            "Duplicates before": old.get("checks", {}).get("Duplicate passages"),
            "Duplicates now": row.get("checks", {}).get("Duplicate passages"),
            "Subject resolved": row.get("checks", {}).get("Subject resolved in query"),
            "Citation present": row.get("checks", {}).get("Citation present"),
            "Uncited units": row.get("checks", {}).get("Uncited text units (heuristic)"),
            "JSON leaked": row.get("checks", {}).get("Source JSON leaked"),
            "Missing evidence acknowledged": row.get("checks", {}).get("Missing evidence acknowledged"),
            "Current seconds": row.get("seconds"), "Evidence result": row.get("Evidence result", "ERROR"), "Error": row.get("error", ""),
        })
    current_capabilities = next((row["capabilities"] for row in report["results"] if "capabilities" in row), {})
    baseline_capabilities = next((row.get("capabilities", {}) for row in (baseline or {}).get("results", []) if "capabilities" in row), {})
    if current_capabilities:
        st.write("Retrieval capabilities")
        st.dataframe([{"Feature": name,
                       "Baseline": "Implemented" if baseline_capabilities.get(name) else "Missing",
                       "Current": "Implemented" if present else "Missing"}
                      for name, present in current_capabilities.items()], hide_index=True)
    st.write("Question results · evidence checks are separate from answer correctness")
    st.dataframe(summary, hide_index=True, use_container_width=True)
    for row in report["results"]:
        with st.expander(f"{row['id']} · {row['question']}"):
            if "error" in row:
                st.error(row["error"])
                continue
            old = before.get(row["id"], {})
            if old and STAGE != 0:
                st.markdown("**Baseline answer**")
                st.write(old.get("answer", old.get("error", "")))
            st.markdown("**Current answer**")
            st.write(row["answer"])
            st.info("Manual check: " + row["manual_check"])
            st.write("Observed checks", row.get("checks", {}))
            st.caption("Citation presence does not establish sentence-level coverage or support. Missing-evidence checks recognize wording only; read the full answer for contradictions or invented values.")
            st.write("Implemented capabilities", row.get("capabilities", {}))
            show_trace(row["trace"])
    st.download_button("Download this evaluation", json.dumps(report, ensure_ascii=False, indent=2),
                       file_name=f"evaluation_step_{STAGE:02}.json", mime="application/json")
