"""Small, transparent retrieval benchmark used by the CLI and Streamlit demo."""
import time

from icmr_qa.rag import ask, fmt_fact
from icmr_qa.retrieve import hybrid_retrieve


# Expected evidence terms should be checked against the cited ICMR source pages.
QA = [
    ("What is the initial treatment of hyperkalemia in acute kidney injury?", ["calcium gluconate"]),
    ("When should a patient with chronic kidney disease be referred to a nephrologist?", ["refer"]),
    ("What investigations are done for a suspected urinary tract infection?", ["urine"]),
]


def _evidence_text(context):
    return (" ".join(source.get("text", "") for source in context["vector_results"]) + " " +
            " ".join(fmt_fact(fact) for fact in context["graph_results"])).casefold()


def _score(context, keywords):
    evidence = _evidence_text(context)
    matched = [term for term in keywords if term.casefold() in evidence]
    return len(matched), len(keywords), matched


def run_retrieval_evaluation(limit=5):
    """Compare keyword evidence coverage for vector-only and hybrid retrieval."""
    rows = []
    totals = {
        "vector": {"matched": 0, "expected": 0, "complete": 0, "seconds": 0.0},
        "hybrid": {"matched": 0, "expected": 0, "complete": 0, "seconds": 0.0},
    }
    for question, keywords in QA:
        row = {"question": question, "expected_terms": ", ".join(keywords)}
        for name, use_graph in (("vector", False), ("hybrid", True)):
            started = time.perf_counter()
            context = hybrid_retrieve(question, limit, use_graph)
            elapsed = time.perf_counter() - started
            matched, expected, terms = _score(context, keywords)
            stats = totals[name]
            stats["matched"] += matched
            stats["expected"] += expected
            stats["complete"] += int(matched == expected)
            stats["seconds"] += elapsed
            row[f"{name}_terms"] = f"{matched}/{expected}"
            row[f"{name}_complete"] = matched == expected
            row[f"{name}_matched_terms"] = ", ".join(terms) or "—"
            row[f"{name}_seconds"] = elapsed
        rows.append(row)

    for stats in totals.values():
        stats["keyword_coverage"] = (stats["matched"] / stats["expected"]
                                     if stats["expected"] else 0.0)
        stats["complete_rate"] = stats["complete"] / len(QA) if QA else 0.0
        stats["mean_seconds"] = stats["seconds"] / len(QA) if QA else 0.0
    return {"rows": rows, "totals": totals, "question_count": len(QA), "limit": limit}


def run_answer_evaluation(limit=5):
    """Check whether generated answers include the benchmark's expected terms."""
    modes = {}
    for mode, use_graph in (("vector", False), ("hybrid", True)):
        rows = []
        for question, keywords in QA:
            answer = ask(question, limit, use_graph)["answer"].casefold()
            matched = [term for term in keywords if term.casefold() in answer]
            rows.append({
                "question": question,
                "expected_terms": ", ".join(keywords),
                "matched_terms": ", ".join(matched) or "—",
                "passed": len(matched) == len(keywords),
            })
        modes[mode] = {"rows": rows, "passed": sum(row["passed"] for row in rows), "total": len(rows)}
    return modes
