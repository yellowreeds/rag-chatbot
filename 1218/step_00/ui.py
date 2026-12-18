"""Document-first workspace shell. Works with the baseline and all five upgrades."""

from pathlib import Path

import streamlit as st

from citations import highlighted_passage
from workspace import document_status, library_state

BASE = Path(__file__).resolve().parent


def chat_exchange(prompt, answer):
    return [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}]


def show_transcript(messages):
    for message in messages:
        with st.chat_message(message["role"], avatar=":material/person:" if message["role"] == "user" else ":material/description:"):
            st.write(message["content"])
            sources = message.get("sources", [])
            if sources:
                st.caption(f"Sources · {len(sources)} {'passage' if len(sources) == 1 else 'passages'}")
            for number, source in enumerate(sources, 1):
                location = [f"[{number}] {source['name']}"]
                if source.get("drawing_id"):
                    location.append(source.get("sheet") or f"tile {source['tile']}")
                elif source.get("sheet"):
                    location.append(f"sheet {source['sheet']}")
                elif source.get("page") is not None:
                    location.append(f"page {source['page']}")
                location.append(f"passage {source['chunk']}")
                with st.expander(" · ".join(location)):
                    passage, matched = highlighted_passage(source["text"], message["content"], number)
                    if matched:
                        st.caption("Highlighted wording also appears in this answer.")
                        st.html('<div class="source-passage">' + passage + '</div>')
                    else:
                        st.text(source["text"])
                    st.caption("Read the passage to check whether it supports the answer.")
                    if source.get("drawing_id"):
                        from drawing_store import drawing_folder
                        image = Path(source.get("tile_image", "")).resolve()
                        if image.is_relative_to(drawing_folder(source["drawing_id"]).resolve()) and image.is_file():
                            st.image(str(image), caption=f"Original tile {source['tile']} · {source.get('method', '')}", width="stretch")
                        else:
                            st.warning("The original drawing tile is no longer available.")
                        st.caption("Unreviewed extraction. Check the source image before trusting any dimension.")


def overview():
    state = library_state()
    st.title("Your workspace")
    st.write("Ask questions across your documents. Keep the evidence within reach.")
    for error in state["errors"]:
        st.error(error)
    pages = st.session_state.workspace_pages
    documents = state["documents"]
    if not documents:
        heading, body, action, target = (
            "Start with a document", "Add a report, reference, spreadsheet, or scan. Prepare it once, then ask questions with source references.",
            "Add your first document", "documents",
        )
    elif not state["index"]:
        heading = "Get your documents ready"
        body = f"{state['prepared']} of {len(documents)} documents have prepared passages. Update search after preparation to make them available in chat."
        action, target = ("Prepare documents", "documents") if state["prepared"] < len(documents) else ("Update search", "retrieval")
    else:
        heading, body, action, target = (
            "Your documents are ready", f"Search is ready for {len(state['ready_ids'])} documents. Ask a question and open the cited passages to check the evidence.",
            "Start a conversation", "chat",
        )
    with st.container(key="next_action"):
        st.header(heading)
        st.write(body)
        a, b = st.columns([1, 1])
        if a.button(action, type="primary", use_container_width=True):
            st.switch_page(pages[target])
        if b.button("Explore documents", use_container_width=True):
            st.switch_page(pages["documents"])
    st.divider()
    st.header("Document library")
    if not documents:
        st.caption("Your files will appear here after upload. PDF, Word, Hangul, Excel, text, and PNG/JPEG are supported.")
    else:
        st.caption(f"{len(documents)} documents · {len(state['ready_ids'])} searchable")
        for document in documents[:8]:
            with st.container(key=f"library_row_{document['id']}"):
                name, status, action_column = st.columns([3, 2, 1])
                name.write(document["name"])
                status.caption(document_status(document, state))
                if action_column.button("Open", key=f"open_{document['id']}", use_container_width=True):
                    st.session_state.selected_document = document["id"]
                    st.switch_page(pages["documents"])
        if len(documents) > 8:
            st.page_link(pages["documents"], label="View all documents")
    with st.expander("How document answers work"):
        st.write("Upload a file → prepare its text and passages → update search → ask a question. Answers cite passages from the searchable library. General chat is available separately.")


def run_workshop(step):
    from chat_view import chat_page
    from documents import document_page
    from evaluation import evaluation_page
    from retrieval_page import retrieval_page

    st.set_page_config(page_title="Copilot Studio", page_icon=":material/description:", layout="wide", initial_sidebar_state="auto")
    st.html((BASE / "theme.css").read_text())
    (BASE / "data").mkdir(exist_ok=True)
    pages = {
        "overview": st.Page(overview, title="Overview", default=True),
        "chat": st.Page(chat_page, title="Chat", url_path="chat"),
        "documents": st.Page(lambda: document_page(5), title="Documents", url_path="documents"),
        "retrieval": st.Page(lambda: retrieval_page(5), title="Search", url_path="retrieval"),
        "evaluation": st.Page(evaluation_page, title="Before / after", url_path="evaluation"),
    }
    from drawing_page import drawing_page
    pages["drawings"] = st.Page(lambda: drawing_page(5), title="Drawings", url_path="drawings")
    from vision_page import vision_page
    pages["vision"] = st.Page(lambda: vision_page(step), title="Vision comparison", url_path="vision")
    st.session_state.workspace_pages = pages
    navigation = st.navigation(list(pages.values()), position="hidden")
    with st.sidebar:
        with st.container(key="workspace_brand"):
            st.markdown("**Copilot Studio**")
            st.caption("Your document workspace")
        for name, label, icon in (
            ("overview", "Overview", "home"), ("chat", "Chat", "chat_bubble"),
            ("documents", "Documents", "folder_open"), ("retrieval", "Search", "search"),
        ):
            st.page_link(pages[name], label=label, icon=f":material/{icon}:", use_container_width=True)
        st.page_link(pages["drawings"], label="Drawings", icon=":material/architecture:", use_container_width=True)
        st.page_link(pages["vision"], label="Vision comparison", icon=":material/visibility:", use_container_width=True)
        st.divider()
        with st.expander("Tools"):
            st.page_link(pages["evaluation"], label="Previous RAG tests", icon=":material/compare_arrows:")
            st.checkbox("Show diagnostics", key="show_diagnostics")
            st.caption(f"Vision workshop checkpoint {step:02}. Existing document retrieval is unchanged.")
        st.caption("Files and conversations are saved in this app's local data folder.")
    navigation.run()
