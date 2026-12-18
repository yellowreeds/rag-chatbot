"""User-facing search setup and passage preview; ranking details are opt-in."""

import streamlit as st

from indexing import build_index
from inspection import show_trace
from pipeline import retrieve
from workspace import library_state, page_link


def retrieval_page(stage):
    st.title("Search your documents")
    st.write("Make prepared documents available to chat, or find a passage yourself.")
    state = library_state()
    for error in state["errors"]:
        st.error(error)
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
            st.error(f"Search could not be updated. Your files were kept. Check that Ollama and bge-m3 are available. {error}")
        else:
            st.session_state.pop("search_trace", None)
            st.rerun()
    if not state["index"]:
        with st.expander("Search details"):
            st.text(state["issue"])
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
            st.error(f"The search could not be completed: {error}")
        else:
            st.session_state.search_trace = trace
    trace = st.session_state.get("search_trace")
    if trace:
        st.caption("Results for: " + trace["original_query"])
        if not trace["selected"]:
            st.info("No matching passages were found. Try a more specific question or check your document text.")
        for number, item in enumerate(trace["selected"], 1):
            location = f" · sheet {item['sheet']}" if item.get("sheet") else (f" · page {item['page']}" if item.get("page") is not None else "")
            with st.expander(f"{number}. {item['name']}{location} · passage {item['chunk']}", expanded=True):
                st.text(item["text"])
        if st.session_state.get("show_diagnostics"):
            with st.expander("Retrieval diagnostics"):
                show_trace(trace)
