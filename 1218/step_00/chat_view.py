"""Conversation presentation using the existing memory, model and RAG functions."""

from dataclasses import replace
from pathlib import Path

import streamlit as st

import memory as context
from llm import CHAT_ERRORS, ask_ollama
from pipeline import STAGE
from saved_memories import show_saved_memories
from selective_memory import select_saved_facts
from ui import chat_exchange, show_transcript
from workspace import library_state, page_link

BASE = Path(__file__).resolve().parent


def chat_page():
    from rag import answer_from_documents

    st.title("Chat")
    st.write("Find an answer in your documents, with the passages behind it.")
    mode = st.radio("Answer mode", ["Documents", "General chat"], horizontal=True)
    use_documents = mode == "Documents"
    state = st.session_state
    path = BASE / "data" / "chat_memory.json"
    try:
        memory = context.load_memory(path)
    except (OSError, ValueError) as error:
        st.error(f"Your saved conversation could not be opened: {error}")
        return
    if state.get("memory_snapshot") != memory.snapshot():
        state.memory_snapshot = memory.snapshot()
        state.transcript = list(memory.messages)
        state.last_request = None
        state.pop("retrieval_trace", None)

    def save_change(updated, clear_chat=False):
        try:
            context.save_memory(path, memory, updated)
        except (OSError, ValueError) as error:
            st.error(f"Your changes could not be saved: {error}")
            return
        state.memory_snapshot = updated.snapshot()
        if clear_chat:
            state.transcript = []
            state.last_request = None
            state.pop("retrieval_trace", None)
            state.pop("failed_message", None)
            state.pop("failed_error", None)
        st.rerun()

    with st.popover("Conversation options"):
        st.caption("Starting again clears this conversation and its summary. Your documents and saved preferences are kept.")
        if st.button("Start new conversation", disabled=not state.transcript):
            save_change(context.Memory(facts=memory.facts), clear_chat=True)
    show_saved_memories(memory, save_change)

    library = library_state()
    ready = bool(library["index"]) and not library["errors"]
    if use_documents:
        if ready:
            st.caption(f"Using {len(library['ready_ids'])} searchable documents. Open sources beneath an answer to read the evidence.")
        else:
            st.info("Your document search is not ready. Prepare your files, then update search. You can also switch to General chat.")
            a, b = st.columns(2)
            with a:
                page_link("documents", "Prepare documents", icon=":material/folder_open:")
            with b:
                page_link("retrieval", "Update search", icon=":material/sync:")
    else:
        st.caption("General chat uses conversation memory. It does not search your documents.")

    with st.container(key="conversation"):
        if not state.transcript:
            st.header("What would you like to know?")
            st.write("Ask about a requirement, compare details, or find a specific reference in your files." if use_documents else "Ask a question or pick up an idea. Your recent context is remembered.")
        show_transcript(state.transcript)
    retry = False
    if state.get("failed_message"):
        st.error("Your last message could not be completed. Check that Ollama is running and search is up to date, then retry.")
        with st.expander("Error details"):
            st.text(state.get("failed_error", "The request failed."))
        st.text(state.failed_message)
        retry = st.button("Retry last message", disabled=use_documents and not ready)
    prompt = (st.chat_input("Ask about your documents…" if use_documents else "Ask a question…",
                            disabled=use_documents and not ready) or "").strip()
    if retry:
        prompt = state.failed_message
    if prompt:
        selected = select_saved_facts(prompt, memory.facts)
        with st.chat_message("user", avatar=":material/person:"):
            st.write(prompt)
        try:
            with st.status("Finding evidence and preparing your answer…" if use_documents else "Preparing your answer…", expanded=False):
                summary, recent, request = context.prepare_context(memory.summary, memory.messages, prompt, selected)
                sources, remembered = [], None
                if use_documents:
                    if STAGE >= 5:
                        request = context.build_messages(memory.summary, memory.messages[-6:], prompt, selected)
                    answer, request, sources = answer_from_documents(request, prompt)
                else:
                    remembered = context.exact_conversation_value(summary, recent, prompt)
                    answer = ask_ollama(request, {"num_ctx": context.CONTEXT_TOKENS, "num_predict": context.ANSWER_TOKENS, "temperature": 0}, retry_tokens=context.ANSWER_RETRY_TOKENS)
                    if remembered is not None and answer.strip(' ."').casefold() != remembered.casefold():
                        answer = remembered
                exchange = chat_exchange(prompt, answer)
                if sources:
                    exchange[-1]["sources"] = sources
                updated = replace(memory, summary=summary, messages=recent + exchange)
                context.save_memory(path, memory, updated)
        except (*CHAT_ERRORS, OSError, KeyError, TypeError, ImportError, RuntimeError) as error:
            state.failed_message = prompt
            state.failed_error = str(error)
            st.rerun()
        else:
            state.memory_snapshot = updated.snapshot()
            state.transcript.extend(exchange)
            state.pop("failed_message", None)
            state.pop("failed_error", None)
            state.last_request = {"Estimated input tokens": context.estimate_tokens(request),
                                  "Messages sent": request, "Retrieved passages": sources,
                                  "Saved facts included": selected}
            st.rerun()
    if state.get("show_diagnostics"):
        with st.expander("Conversation memory"):
            st.write(memory.summary or "No summary yet.")
            st.caption(f"{len(memory.messages) // 2} saved exchanges · input budget {context.INPUT_BUDGET}")
        if state.last_request:
            with st.expander("Last request · what went to Ollama"):
                st.json(state.last_request)
        if use_documents and state.get("retrieval_trace"):
            from inspection import show_trace
            with st.expander("Retrieval inspector · last document request"):
                show_trace(state.retrieval_trace)
