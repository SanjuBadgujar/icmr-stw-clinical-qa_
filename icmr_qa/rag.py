"""Groq answer generation from retrieved guideline chunks and graph facts."""
from functools import lru_cache

from groq import Groq

from icmr_qa.config import GROQ_API_KEY, GROQ_MODEL
from icmr_qa.errors import UserFacingError, groq_error
from icmr_qa.retrieve import hybrid_retrieve

SYSTEM = ("Answer only from the supplied ICMR context. Do not add medical facts or doses from memory. "
          "If the context is insufficient, say so. This is not a substitute for professional medical care. "
          "Cite the source filename and page wherever available.")


@lru_cache(maxsize=1)
def _client():
    if not GROQ_API_KEY:
        raise UserFacingError("groq_key_missing", 503,
                              "Groq is not configured (HTTP 503).",
                              "Set GROQ_API_KEY in .env or Streamlit Secrets, then restart the app.")
    return Groq(api_key=GROQ_API_KEY)


def fmt_fact(g):
    if g.get("outgoing", True):
        line = f"{g['condition']} --{g['relation']}--> {g['entity']}"
    else:
        line = f"{g['entity']} --{g['relation']}--> {g['condition']}"
    extra = ", ".join(f"{k}={g[k]}" for k in ("dose", "route", "duration", "frequency", "treatment_line")
                      if g.get(k))
    if extra:
        line += f" ({extra})"
    return f"{line} [{g.get('source')} p.{g.get('page')}] evidence: {g.get('evidence')}"


def ask(question, top_k=5, use_graph=True):
    ctx = hybrid_retrieve(question, top_k, use_graph)
    sources, graph = ctx["vector_results"], ctx["graph_results"]
    if not sources and not graph:
        return dict(answer="I could not find supporting information in the indexed ICMR documents.",
                    sources=[], graph=[], question=question)
    text = "VECTOR SOURCES:\n" + "".join(
        f"\n[{s.get('source')} page {s.get('page')} | {s.get('condition')} | {s.get('section')}]\n{s.get('text')}\n"
        for s in sources)
    if graph:
        text += "\nKNOWLEDGE GRAPH FACTS:\n" + "\n".join(fmt_fact(g) for g in graph)
    try:
        r = _client().chat.completions.create(
            model=GROQ_MODEL, temperature=0,
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": f"QUESTION:\n{question}\n\nCONTEXT:\n{text}"}])
    except UserFacingError:
        raise
    except Exception as exc:
        raise groq_error(exc) from exc
    return dict(answer=r.choices[0].message.content, sources=sources, graph=graph, question=question)
