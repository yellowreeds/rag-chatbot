"""Library presentation and preparation using the existing document services."""

import base64

import streamlit as st

from chunking import chunk_document
from ocr import extract_pages
import storage
from diagnostics import log_event, log_error
from workspace import document_status, library_state, page_link


def mutate(action, message):
    try:
        action()
    except Exception as error:
        log_error("document_update", error)
        st.error("The document could not be updated. Check Ollama and try again.")
    else:
        st.session_state.document_notice = message
        st.rerun()


def prepare(document, force_ocr, size, overlap):
    if overlap >= size:
        raise ValueError("Overlapping words must be fewer than words per passage.")
    with st.status("Preparing your document…", expanded=True) as status:
        st.write("Reading text and images. Qwen reads text from scans and images, including Korean and English.")
        pages = extract_pages(document["original_name"], base64.b64decode(document["content"]), force_ocr)
        updated = {**document, "text": "\n\n".join(page["text"] for page in pages), "pages": pages}
        st.write("Preparing searchable passages…")
        chunks = chunk_document(updated, size, overlap)
        storage.write_document({**updated, "chunks": chunks, "chunk_size": size, "overlap": overlap}, document)
        status.update(label="Document prepared", state="complete", expanded=False)


def document_page(step):
    st.title("Documents")
    st.write("Add your files, prepare their content, and make them available to chat.")
    notice = st.session_state.pop("document_notice", None)
    if notice:
        st.success(notice)
    generation = st.session_state.get("upload_generation", 0)
    with st.expander("Add a document", expanded=not bool(list(storage.DATA.glob("*.json")))):
        with st.form(f"upload_{generation}"):
            files = st.file_uploader("Choose files", accept_multiple_files=True, type=["txt", "pdf", "docx", "hwp", "hwpx", "xlsx", "png", "jpg", "jpeg"])
            st.caption("PDF, Word, Hangul, Excel, text, or PNG/JPEG · up to 10 MB per file")
            submitted = st.form_submit_button("Upload documents", type="primary")
        if submitted:
            if not files:
                st.warning("Choose one or more files to upload.")
            else:
                uploaded, failures = [], []
                for file in files:
                    try:
                        uploaded.append(storage.upload_document(file.name, file.getvalue()))
                    except (OSError, ValueError) as error:
                        log_error("document_upload", error, name=file.name)
                        failures.append(f"{file.name}: could not be added. Check its format and file size.")
                if uploaded:
                    st.session_state.selected_document = uploaded[-1]["id"]
                    st.session_state.upload_generation = generation + 1
                    st.session_state.document_notice = f"Uploaded {len(uploaded)} documents. Choose Process to prepare their text and passages."
                if failures:
                    st.session_state.upload_failures = failures
                st.rerun()
    for failure in st.session_state.pop("upload_failures", []):
        st.error(failure)

    state = library_state()
    for error in state["errors"]:
        log_event("library_read", error=error)
        st.error("A saved document could not be opened. Re-upload its original file.")
    documents = state["documents"]
    if not documents:
        st.header("Your library starts here")
        st.write("Upload a document above. Its original file stays available, and you can review the extracted text before asking questions.")
        return
    pending = [document for document in documents if not document["chunks"]]
    st.caption("Process extracts text and creates passages for all documents that are not prepared yet.")
    if st.button("Process", type="primary", disabled=not pending):
        completed, failures = 0, []
        for document in pending:
            try:
                prepare(document, False, 150, 30)
                completed += 1
            except Exception as error:
                log_error("document_extraction", error, document_id=document["id"])
                failures.append(f"{document['name']}: could not be read completely. Check Ollama and try again.")
        st.session_state.document_notice = f"Processed {completed} documents. Build the index in Search next."
        st.session_state.upload_failures = failures
        st.rerun()
    st.caption(f"{len(documents)} documents · {state['prepared']} prepared · {len(state['ready_ids'])} searchable")
    if state["prepared"] and not state["index"]:
        st.info("Search needs updating before chat can use your prepared documents.")
        page_link("retrieval", "Update search", icon=":material/sync:")
    query = st.text_input("Find a document", placeholder="Search by file name")
    options = {doc["id"]: doc for doc in documents if query.casefold() in doc["name"].casefold()}
    if not options:
        st.info("No matching documents. Try a different file name.")
        return
    if st.session_state.get("selected_document") not in options:
        st.session_state.selected_document = next(iter(options))
    identifier = st.selectbox("Choose a document", list(options), key="selected_document",
                              format_func=lambda key: options[key]["name"])
    document = options[identifier]
    st.header(document["name"])
    st.caption(document_status(document, state))
    st.caption(f"Original file: {document['original_name']}")
    with st.expander("Preparation options"):
        st.caption("Defaults work for most files. Vision processing may take longer on scanned documents.")
        force_ocr = st.checkbox("Read every PDF page with Qwen", key=f"ocr_{identifier}",
                                help="For PDFs with mixed scanned content or a faulty text layer.")
        a, b = st.columns(2)
        size = a.number_input("Words per chunk", min_value=20, max_value=1000, value=document.get("chunk_size") or 150,
                              step=10, key=f"size_{identifier}")
        overlap = b.number_input("Overlapping words", min_value=0, max_value=500, value=document.get("overlap") if document.get("overlap") is not None else 30,
                                 step=5, key=f"overlap_{identifier}")
    if document["text"] or document["chunks"]:
        st.caption("Preparing again replaces the extracted text and passages. Your original file is kept.")
    with st.expander("Advanced · reprocess this document"):
        if st.button("Reprocess selected document"):
            mutate(lambda: prepare(document, force_ocr, size, overlap), "Document prepared. Build the index to use this version in chat.")
    preview, passages, manage = st.tabs(["Text preview", "Passages", "File details"])
    with preview:
        if document["text"]:
            st.caption(f"{len(document['text'].split()):,} words extracted")
            pages = document.get("pages", [])
            if pages:
                for page in pages:
                    label = f"Sheet {page['sheet']}" if page.get("sheet") else (f"Page {page['page']}" if page.get("page") is not None else "Document text")
                    with st.expander(label, expanded=len(pages) == 1):
                        st.caption(page["method"])
                        st.text(page["text"] or "No readable text on this page.")
                        if page.get("tiles"):
                            with st.expander("View source images"):
                                for tile in page["tiles"]:
                                    st.image(tile["image"], caption=f"Source image {tile['tile']}", width="stretch")
            else:
                st.text(document["text"])
        else:
            st.info("Prepare this document to review its extracted text here.")
    with passages:
        if not document["chunks"]:
            st.info("Prepared passages will appear here. They keep source references attached to the text.")
        for chunk in document["chunks"]:
            location = f" · sheet {chunk['sheet']}" if chunk.get("sheet") else (f" · page {chunk['page']}" if chunk.get("page") is not None else "")
            with st.expander(f"Passage {chunk['number']}{location}"):
                st.text(chunk["text"])
    with manage:
        st.download_button("Download original", base64.b64decode(document["content"]), file_name=document["original_name"])
        with st.form("rename_" + identifier):
            name = st.text_input("Display name", value=document["name"], max_chars=120)
            if st.form_submit_button("Save name"):
                mutate(lambda: storage.rename_document(document, name), "Document renamed.")
        with st.expander("Delete document"):
            st.write("This removes the file, its extracted text, and its passages. Update search after deleting it.")
            confirmed = st.checkbox("I want to permanently delete this document", key=f"delete_{identifier}")
            if st.button("Delete document", disabled=not confirmed):
                mutate(lambda: storage.delete_document(document), "Document deleted. Update search to refresh the library.")
