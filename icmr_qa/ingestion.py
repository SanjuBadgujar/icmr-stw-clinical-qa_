"""Shared browser/API PDF upload and full indexing workflow."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
from functools import wraps
from threading import RLock

from icmr_qa.config import (GRAPH_BACKEND, GROQ_API_KEY, NEO4J_PASS, PDF_DIR,
                            TRIPLES_FILE, UPLOAD_MAX_BATCH_BYTES, UPLOAD_MAX_FILE_BYTES,
                            UPLOAD_MAX_FILES)
from icmr_qa.errors import UserFacingError

_INGESTION_LOCK = RLock()


def _serialized_ingestion(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with _INGESTION_LOCK:
            return function(*args, **kwargs)
    return wrapped


def _safe_filename(filename):
    leaf = PurePosixPath(str(filename or "").replace("\\", "/")).name
    if not leaf.lower().endswith(".pdf"):
        raise ValueError(f"{leaf or 'Each upload'} must be a PDF file.")
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(leaf).stem).strip("._") or "guideline"
    return f"{stem}.pdf"


def _digest(content):
    return hashlib.sha256(content).hexdigest()


def _plan_uploads(files):
    if not files:
        raise ValueError("Choose at least one PDF to upload.")
    if len(files) > UPLOAD_MAX_FILES:
        raise ValueError(f"Upload at most {UPLOAD_MAX_FILES} PDFs at a time.")

    total_bytes = 0
    plans, skipped = [], []
    os.makedirs(PDF_DIR, exist_ok=True)
    occupied = {}
    for existing in Path(PDF_DIR).glob("*.pdf"):
        try:
            occupied[existing.name] = _digest(existing.read_bytes())
        except OSError:
            continue

    for filename, content in files:
        if not isinstance(content, bytes) or b"%PDF-" not in content[:1024]:
            raise ValueError(f"{filename}: file contents are not a valid PDF.")
        if len(content) > UPLOAD_MAX_FILE_BYTES:
            max_mb = UPLOAD_MAX_FILE_BYTES // (1024 * 1024)
            raise ValueError(f"{filename}: file exceeds the {max_mb} MB per-file limit.")
        total_bytes += len(content)
        if total_bytes > UPLOAD_MAX_BATCH_BYTES:
            max_mb = UPLOAD_MAX_BATCH_BYTES // (1024 * 1024)
            raise ValueError(f"The selected files exceed the {max_mb} MB batch limit.")

        safe_name = _safe_filename(filename)
        content_hash = _digest(content)
        current_hash = occupied.get(safe_name)
        if current_hash == content_hash:
            skipped.append(safe_name)
            continue
        if current_hash is not None:
            stem = Path(safe_name).stem
            safe_name = f"{stem}_{content_hash[:10]}.pdf"
            suffix = 1
            while safe_name in occupied and occupied[safe_name] != content_hash:
                safe_name = f"{stem}_{content_hash[:10]}_{suffix}.pdf"
                suffix += 1
            if occupied.get(safe_name) == content_hash:
                skipped.append(safe_name)
                continue
        occupied[safe_name] = content_hash
        plans.append((safe_name, content))
    return plans, skipped


@_serialized_ingestion
def refresh_graph_index():
    """Retry pending graph extraction and refresh the configured graph store."""
    if not GROQ_API_KEY:
        raise UserFacingError("groq_key_missing", 503, "Groq is not configured (HTTP 503).",
                              "Set GROQ_API_KEY in .env or Streamlit Secrets, then restart the app.")
    if GRAPH_BACKEND == "neo4j" and not NEO4J_PASS:
        raise RuntimeError("Set NEO4J_URI, NEO4J_USER, and NEO4J_PASS before updating Neo4j.")

    from icmr_qa.extract_kg import extract_kg
    extraction = extract_kg()
    Path(TRIPLES_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(TRIPLES_FILE).touch(exist_ok=True)

    if GRAPH_BACKEND == "neo4j":
        from icmr_qa.load_neo4j import load_graph
        graph_summary = load_graph(wipe=False)
    else:
        from icmr_qa.build_graph import build_graph
        graph_summary = build_graph()

    from icmr_qa.retrieve import clear_retrieval_cache
    clear_retrieval_cache()
    return {**extraction, "graph": graph_summary}


@_serialized_ingestion
def rebuild_pdf_library(uploaded=None, skipped=None):
    """Reparse saved PDFs and rebuild the vector index and knowledge graph."""
    if not list(Path(PDF_DIR).glob("*.pdf")):
        raise ValueError(f"No PDF files are saved under {PDF_DIR}.")
    if not GROQ_API_KEY:
        raise UserFacingError("groq_key_missing", 503, "Groq is not configured (HTTP 503).",
                              "Set GROQ_API_KEY in .env or Streamlit Secrets, then restart the app.")
    if GRAPH_BACKEND == "neo4j" and not NEO4J_PASS:
        raise RuntimeError("Set NEO4J_URI, NEO4J_USER, and NEO4J_PASS before updating Neo4j.")

    from icmr_qa.parse_pdfs import parse_pdfs
    from icmr_qa.index_vectors import index_vectors

    chunks = parse_pdfs()
    vector_points = index_vectors()
    graph_result = refresh_graph_index()
    return {
        "uploaded": uploaded or [],
        "skipped": skipped or [],
        "rebuilt": True,
        "chunks": len(chunks),
        "vector_points": vector_points,
        "triples": graph_result["triples"],
        "failed_extractions": graph_result["failed_chunks"],
        "provider_error": graph_result.get("provider_error"),
        "graph": graph_result["graph"],
    }


@_serialized_ingestion
def ingest_uploaded_pdfs(files):
    """Save new PDFs, parse all source PDFs, rebuild indexes, and refresh the graph.

    `files` is an iterable of `(filename, bytes)` pairs. Repeated identical files
    are skipped; uploaded content never overwrites a previously saved PDF.
    """
    plans, skipped = _plan_uploads(list(files))
    if not plans:
        return {"uploaded": [], "skipped": skipped, "chunks": 0, "vector_points": 0, "triples": 0}

    saved = []
    try:
        for name, content in plans:
            path = Path(PDF_DIR) / name
            with path.open("xb") as target:
                target.write(content)
            saved.append(name)

        return rebuild_pdf_library(uploaded=saved, skipped=skipped)
    except UserFacingError:
        raise
    except Exception as exc:
        raise RuntimeError(
            f"Ingestion failed after saving {', '.join(saved) or 'no files'}. "
            "Uploaded PDFs are retained; review the error before retrying."
        ) from exc
