"""User-facing search setup and passage preview; ranking details are opt-in."""

import streamlit as st

from indexing import build_index
from diagnostics import log_event, log_error
from pipeline import retrieve
from workspace import library_state, page_link


def retrieval_page(stage):
    st.title("Search your documents")
    st.write("Make prepared documents available to chat, or find a passage yourself.")
    state = library_state()
    for error in state["errors"]:
        log_event("library_read",error=error)
        st.error("A saved document could not be opened. Re-upload its original file.")
    pending = [doc for doc in state["documents"] if not doc["chunks"]]
    if pending:
        st.warning(f"Process all documents first. {len(pending)} documents still need preparation.")
        page_link("documents", "Process documents", icon=":material/folder_open:")
        return
    if not state["prepared"]:
        st.info("Prepare at least one document before updating search.")
        page_link("documents", "Prepare documents", icon=":material/folder_open:")
        return
    if state["index"]:
        st.success(f"Search is ready for {len(state['ready_ids'])} documents.")
    else:
        st.warning("Search needs updating. Your prepared files are kept, but chat cannot use them until this finishes.")
    if st.button("Build index", type="primary" if not state["index"] else "secondary"):
        try:
            with st.status("Updating document search…", expanded=False):
                build_index()
        except Exception as error:
            log_error("index_build",error)
            st.error("Search could not be updated. Check that Ollama and bge-m3 are available, then try again.")
        else:
            st.session_state.pop("search_trace", None)
            st.rerun()
    if not state["index"]:
        return
    st.divider()
    st.header("Find a passage")
    with st.form("search"):
        query = st.text_input("Question in English or Korean", placeholder="What would you like to find?")
        submitted = st.form_submit_button("Search passages", type="primary")
    if submitted:
        try:
            with st.status("Searching your documents…", expanded=False):
                _, trace = retrieve(query)
        except Exception as error:
            st.session_state.pop("search_trace", None)
            log_error("document_search",error,question=query)
            st.error("Search could not finish. Check Ollama and try again.")
        else:
            st.session_state.search_trace = trace
            log_event("document_search",question=query,trace=trace)
    trace = st.session_state.get("search_trace")
    if trace:
        st.caption("Results for: " + trace["original_query"])
        if not trace["selected"]:
            st.info("No matching passages were found. Try a more specific question or check your document text.")
        for number, item in enumerate(trace["selected"], 1):
            location = f" · sheet {item['sheet']}" if item.get("sheet") else (f" · page {item['page']}" if item.get("page") is not None else "")
            with st.expander(f"{number}. {item['name']}{location} · passage {item['chunk']}", expanded=True):
                st.text(item["text"])
