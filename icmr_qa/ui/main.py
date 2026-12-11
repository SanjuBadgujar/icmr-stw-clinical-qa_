"""Streamlit page composition and request lifecycle."""
import os
import logging
import time
from pathlib import Path

import streamlit as st

from icmr_qa.rag import ask
from icmr_qa.config import PDF_DIR, UPLOAD_MAX_FILES, UPLOAD_MAX_FILE_BYTES, UPLOAD_MAX_BATCH_BYTES
from icmr_qa.ingestion import ingest_uploaded_pdfs, rebuild_pdf_library, refresh_graph_index
from icmr_qa.errors import UserFacingError
from icmr_qa.ui.evaluation_panel import render_evaluation_panel
from icmr_qa.ui.results import render_results
from icmr_qa.ui.styles import apply_styles


EXAMPLE_QUESTIONS = (
    "How is acute kidney injury managed?",
    "When is dialysis indicated?",
    "What are the red flags for hemodialysis?",
)


def _render_sidebar():
    with st.sidebar:
        st.markdown("### 🩺 ICMR STW")
        st.caption("Clinical guidance explorer")
        st.markdown("---")
        st.markdown("**Retrieval settings**")
        use_graph = st.checkbox(
            "Include knowledge graph", value=True,
            help="Add connected conditions, treatments and other graph facts.",
        )
        top_k = st.slider(
            "Source passages", 3, 10, 5,
            help="Number of guideline passages to retrieve for each question.",
        )
        st.markdown("---")
        st.caption("Answers use indexed ICMR Standard Treatment Workflows. Check the cited passages before relying on the response.")
        st.markdown("---")
        st.markdown("**Reading the results**")
        st.caption("Source similarity describes how closely a passage matches your question. It is not a probability that the answer is correct.")
    return use_graph, top_k


def _render_question_form():
    st.markdown("#### Ask ICMR guidance")
    st.caption("Search the indexed workflows and review the cited passages and graph facts.")
    st.markdown("**Try an example**")
    columns = st.columns(len(EXAMPLE_QUESTIONS))
    for column, example in zip(columns, EXAMPLE_QUESTIONS):
        if column.button(example, use_container_width=True):
            st.session_state.question = example

    st.session_state.setdefault("question", "")
    with st.form("question_form"):
        question = st.text_input(
            "Ask a clinical question", key="question",
            placeholder="For example: What are the initial steps for acute kidney injury?",
        )
        submitted = st.form_submit_button(
            "Search ICMR guidance", type="primary", use_container_width=True,
        )
    return question, submitted


def _render_upload_section():
    st.markdown("#### Add guideline PDFs")
    st.caption("Add ICMR workflow PDFs to this app's searchable library. The app prepares the text, search index, and knowledge graph for you.")
    library_count = len(list(Path(PDF_DIR).glob("*.pdf")))
    st.caption(f"Current library: {library_count} PDF(s) · {PDF_DIR}")
    mode = st.radio("How many files?", ("One PDF", "Several PDFs"), horizontal=True, key="pdf_upload_mode")
    multiple = mode == "Several PDFs"
    selected = st.file_uploader(
        "Select PDF file(s)", type=["pdf"], accept_multiple_files=multiple,
        key=f"pdf_upload_{mode}",
        help=f"Up to {UPLOAD_MAX_FILES} PDFs; {UPLOAD_MAX_FILE_BYTES // (1024 * 1024)} MB per file and {UPLOAD_MAX_BATCH_BYTES // (1024 * 1024)} MB total.",
    )
    if st.button("Add PDFs to searchable library", type="primary", key="process_pdf_upload", use_container_width=True):
        st.session_state.upload_error = None
        st.session_state.upload_summary = None
        files = selected if multiple else ([selected] if selected else [])
        if not files:
            st.warning("Choose at least one PDF first.")
        elif len(files) > UPLOAD_MAX_FILES:
            st.warning(f"Select no more than {UPLOAD_MAX_FILES} files.")
        elif any(file.size > UPLOAD_MAX_FILE_BYTES for file in files):
            st.warning(f"Each PDF must be at most {UPLOAD_MAX_FILE_BYTES // (1024 * 1024)} MB.")
        elif sum(file.size for file in files) > UPLOAD_MAX_BATCH_BYTES:
            st.warning(f"The selected PDFs exceed the {UPLOAD_MAX_BATCH_BYTES // (1024 * 1024)} MB batch limit.")
        else:
            payloads = [(file.name, file.getvalue()) for file in files]
            try:
                with st.spinner("Preparing documents and updating search and graph indexes..."):
                    st.session_state.upload_summary = ingest_uploaded_pdfs(payloads)
                    st.session_state.result = None
                st.session_state.sources_page = 0
                st.session_state.graph_facts_page = 0
            except Exception as exc:
                st.session_state.upload_error = (exc.as_dict() if isinstance(exc, UserFacingError) else {
                    "code": "upload_failed", "status_code": 500,
                    "message": "Upload processing could not be completed.",
                    "action": "Check the server logs and try again.",
                })

    with st.expander("Rebuild from PDFs already saved"):
        st.caption("Use this if a previous upload was saved but indexing stopped partway through.")
        if st.button("Rebuild search and graph indexes", key="rebuild_pdf_library"):
            st.session_state.upload_error = None
            try:
                with st.spinner("Reparsing saved PDFs and rebuilding indexes..."):
                    st.session_state.upload_summary = rebuild_pdf_library()
                    st.session_state.result = None
                st.session_state.sources_page = 0
                st.session_state.graph_facts_page = 0
            except Exception as exc:
                st.session_state.upload_error = (exc.as_dict() if isinstance(exc, UserFacingError) else {
                    "code": "rebuild_failed", "status_code": 500,
                    "message": "The library could not be rebuilt.",
                    "action": "Check the server logs and try again.",
                })

    upload_error = st.session_state.get("upload_error")
    if upload_error:
        if isinstance(upload_error, dict):
            st.error(f"{upload_error.get('message', 'Upload processing failed')} · {upload_error.get('code')} · HTTP {upload_error.get('status_code')}")
            st.info(upload_error.get("action", "Check the configuration and try again."))
        else:
            st.error(f"Upload processing failed: {upload_error}")
    summary = st.session_state.get("upload_summary")
    if not summary:
        st.caption("PDF only. Existing files stay in the library; identical files are skipped.")
        return

    if summary.get("uploaded"):
        st.success(
            f"Added {len(summary['uploaded'])} PDF(s): {summary['chunks']} text sections, "
            f"{summary['vector_points']} searchable records, {summary['triples']} graph facts."
        )
    elif summary.get("rebuilt"):
        st.success(
            f"Library rebuilt: {summary['chunks']} text sections, "
            f"{summary['vector_points']} searchable records, {summary['triples']} graph facts."
        )
    elif summary.get("skipped"):
        st.info("These PDFs are already in the library; no reprocessing was needed.")

    if summary.get("skipped"):
        st.caption(f"Already present: {', '.join(summary['skipped'])}")
    if summary.get("failed_extractions"):
        provider_error = summary.get("provider_error")
        if provider_error:
            st.error(f"{provider_error.get('message', 'Graph extraction could not complete')} · {provider_error.get('code')} · HTTP {provider_error.get('status_code')}")
            st.info(provider_error.get("action", "Retry after resolving the provider issue."))
        else:
            st.warning(f"Graph extraction is pending for {len(summary['failed_extractions'])} text section(s).")
        if st.button("Retry graph extraction", key="retry_graph_extraction"):
            try:
                with st.spinner("Retrying graph extraction and refreshing the graph..."):
                    graph_result = refresh_graph_index()
                summary["triples"] = graph_result["triples"]
                summary["failed_extractions"] = graph_result["failed_chunks"]
                summary["provider_error"] = graph_result.get("provider_error")
                summary["graph"] = graph_result["graph"]
                st.session_state.upload_summary = summary
                st.rerun()
            except Exception as exc:
                if isinstance(exc, UserFacingError):
                    st.error(f"{exc.message} · {exc.code} · HTTP {exc.status_code}")
                    st.info(exc.action)
                else:
                    st.error("Graph update failed. Check the server logs and try again.")

def _submit_question(question, submitted, top_k, use_graph):
    st.session_state.setdefault("question_count", 0)
    st.session_state.setdefault("last_question_time", 0.0)
    st.session_state.setdefault("result", None)
    if not submitted or not question.strip():
        return
    if st.session_state.question_count >= 15:
        st.warning("Session limit reached. Please refresh later.")
        return
    if time.time() - st.session_state.last_question_time < 3:
        st.warning("Please wait a few seconds between questions.")
        return

    st.session_state.question_count += 1
    st.session_state.last_question_time = time.time()
    try:
        with st.spinner("Searching ICMR workflows and assembling source references…"):
            st.session_state.result = ask(question.strip(), top_k, use_graph)
        st.session_state.sources_page = 0
        st.session_state.graph_facts_page = 0
    except Exception as exc:
        logging.exception("Search request failed")
        if isinstance(exc, UserFacingError):
            st.session_state.result = {"error": exc.as_dict()}
        else:
            st.session_state.result = {"error": {
                "code": "internal_error", "status_code": 500,
                "error_type": type(exc).__name__,
                "message": f"The search failed with {type(exc).__name__}.",
                "action": "Check the server logs for the traceback and verify the configured vector and graph database connections.",
            }}


def render_app():
    st.set_page_config(
        page_title="ICMR Clinical Q&A", page_icon="🩺", layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_styles()

    access_code = os.getenv("APP_PASSCODE")
    if access_code and st.text_input("Access code", type="password") != access_code:
        st.stop()

    use_graph, top_k = _render_sidebar()
    st.markdown("""
    <section class="hero">
      <div class="eyebrow">ICMR · Standard Treatment Workflows</div>
      <h1>Explore ICMR treatment workflows</h1>
      <p>Add guideline PDFs to your searchable library, then ask clinical questions. Responses include matching source passages and knowledge graph context.</p>
    </section>
    """, unsafe_allow_html=True)

    upload_column, question_column = st.columns([1.05, 1.5], gap="large")
    with upload_column:
        with st.container(border=True):
            _render_upload_section()
    with question_column:
        with st.container(border=True):
            question, submitted = _render_question_form()
    _submit_question(question, submitted, top_k, use_graph)
    render_evaluation_panel(top_k)
    render_results(st.session_state.get("result"))
