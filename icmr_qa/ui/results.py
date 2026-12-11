import streamlit as st

from icmr_qa.ui.graph_view import render_graph_view
from icmr_qa.ui.pagination import paginated_items


def _best_similarity(sources):
    scores = []
    for source in sources:
        try:
            scores.append(float(source.get("score", 0)))
        except (TypeError, ValueError):
            continue
    return max(scores) if scores else None


def _render_sources(sources):
    if not sources:
        st.info("No source passages were retrieved for this question.")
        return
    page_size = 3
    page_sources = paginated_items(sources, key="sources", page_size=page_size)
    page_offset = st.session_state.get("sources_page", 0) * page_size
    for index, source in enumerate(page_sources, page_offset + 1):
        title = f"{index}. {source.get('source', 'ICMR source')} · p.{source.get('page', '—')}"
        with st.container(border=True):
            st.markdown(f"**{title}**")
            try:
                score = f"similarity {float(source.get('score')):.3f}"
            except (TypeError, ValueError):
                score = "similarity unavailable"
            condition = source.get("condition", "Condition not specified")
            section = source.get("section", "Section not specified")
            st.caption(f"{condition} · {section} · {score}")
            st.markdown(source.get("text", ""))


def render_results(result):
    if not result:
        st.markdown('<div class="notice">Start with an example question or enter your own question above.</div>', unsafe_allow_html=True)
        return
    if result.get("error"):
        error = result["error"]
        if isinstance(error, dict):
            error_type = error.get("error_type")
            code = error_type or error.get("code", "error")
            st.error(f"{error.get('message', 'Could not complete the search')} · {code} · HTTP {error.get('status_code', 'unknown')}")
            st.info(error.get("action", "Check the configuration and try again."))
        else:
            st.error(f"Could not complete the search: {error}")
        return

    sources = result.get("sources", [])
    graph = result.get("graph", [])
    st.markdown('<div class="section-label">Your guideline-based response</div>', unsafe_allow_html=True)
    if result.get("question"):
        st.caption(f"Question: {result['question']}")
    answer_column, evidence_column = st.columns([2.4, 1])
    with answer_column:
        st.markdown('<div class="answer-card"><h3>Guideline-based answer</h3>', unsafe_allow_html=True)
        st.markdown(result.get("answer", "No answer was returned."))
        st.markdown("</div>", unsafe_allow_html=True)
    with evidence_column:
        best_score = _best_similarity(sources)
        st.markdown("<div class='section-label'>Evidence snapshot</div>", unsafe_allow_html=True)
        st.metric("Best source similarity", f"{best_score:.2f}" if best_score is not None else "—")
        st.progress(max(0.0, min(1.0, best_score)) if best_score is not None else 0)
        st.caption("Similarity of the closest passage to your question. Not a percentage or answer-accuracy score.")
        st.metric("Guideline passages", len(sources))
        st.metric("Graph facts", len(graph))

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown('<div class="notice"><strong>How to use this answer:</strong> Open the retrieved passages below and check that they support the response. The match score measures search relevance only; it does not confirm that every statement is correct. Educational prototype · Not medical advice.</div>', unsafe_allow_html=True)
    source_tab, graph_tab = st.tabs([f"Guideline sources · {len(sources)}", f"Knowledge graph · {len(graph)}"])
    with source_tab:
        _render_sources(sources)
    with graph_tab:
        render_graph_view(graph)
