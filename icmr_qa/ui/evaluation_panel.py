import streamlit as st

from icmr_qa.evaluation import run_retrieval_evaluation


def render_evaluation_panel(top_k):
    """Render the curated vector-only versus hybrid retrieval benchmark."""
    st.session_state.setdefault("evaluation", None)
    with st.expander("Project evaluation · retrieval benchmark", expanded=False):
        st.markdown("**Check retrieval against a small, curated question set**")
        st.caption("This benchmark checks whether expected evidence terms appear in retrieved passages and graph facts. It evaluates retrieval only, not generated-answer correctness or clinical accuracy.")
        if st.button("Run retrieval benchmark", key="run_retrieval_eval"):
            try:
                with st.spinner("Running vector-only and hybrid retrieval on the benchmark questions…"):
                    st.session_state.evaluation = run_retrieval_evaluation(top_k)
            except Exception as exc:
                st.session_state.evaluation = {"error": str(exc)}

        evaluation = st.session_state.evaluation
        if not evaluation:
            st.caption("Run the benchmark to compare vector-only and vector-plus-graph retrieval.")
            return
        if evaluation.get("error"):
            st.error(f"Evaluation could not complete: {evaluation['error']}")
            return

        vector = evaluation["totals"]["vector"]
        hybrid = evaluation["totals"]["hybrid"]
        st.caption(f"Benchmark size: {evaluation['question_count']} curated questions · {evaluation['limit']} passages per question")
        metrics = st.columns(3)
        metrics[0].metric("Vector keyword coverage", f"{vector['keyword_coverage']:.0%}")
        metrics[1].metric(
            "Hybrid keyword coverage", f"{hybrid['keyword_coverage']:.0%}",
            delta=f"{hybrid['keyword_coverage'] - vector['keyword_coverage']:+.0%}",
        )
        metrics[2].metric("Hybrid complete matches", f"{hybrid['complete']}/{evaluation['question_count']}")
        st.caption(f"Mean retrieval time: vector {vector['mean_seconds']:.2f}s · hybrid {hybrid['mean_seconds']:.2f}s. Times include cache effects when Redis is enabled.")

        rows = [{
            "Question": row["question"],
            "Expected evidence": row["expected_terms"],
            "Vector terms found": row["vector_terms"],
            "Hybrid terms found": row["hybrid_terms"],
            "Hybrid found all": "Yes" if row["hybrid_complete"] else "No",
        } for row in evaluation["rows"]]
        st.dataframe(rows, use_container_width=True, hide_index=True)
