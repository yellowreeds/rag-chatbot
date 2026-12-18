"""Read current library/search readiness for the interface; never change source data."""

import streamlit as st

import storage
from indexing import load_index


def library_state():
    documents, errors = [], []
    for path in sorted(storage.DATA.glob("*.json")):
        try:
            documents.append(storage.read_document(path.stem))
        except (OSError, ValueError, KeyError, TypeError) as error:
            errors.append(f"Could not read {path.name}: {error}")
    index, issue = None, "Prepare a document, then update search."
    if documents and any(document["chunks"] for document in documents):
        try:
            index, _ = load_index()
        except (OSError, ValueError, KeyError, TypeError) as error:
            issue = str(error)
    ready = {item["document_id"] for item in index["records"]} if index else set()
    return {
        "documents": documents, "errors": errors, "ready_ids": ready,
        "index": index, "issue": issue,
        "prepared": sum(bool(document["chunks"]) for document in documents),
    }


def document_status(document, state):
    if document["id"] in state["ready_ids"]:
        return "Searchable"
    if document["chunks"]:
        return "Prepared · update search"
    if document["text"]:
        return "Text extracted · prepare passages"
    return "Uploaded · needs preparation"


def page_link(name, label, **kwargs):
    st.page_link(st.session_state["workspace_pages"][name], label=label, **kwargs)
