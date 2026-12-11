"""Graph search with two backends and one output format.
local : data/graph.json loaded into memory (free, deployable, no account)
neo4j : optional, if you loaded the graph with load_neo4j.py"""
import json
import os
from functools import lru_cache

from rapidfuzz import fuzz

from icmr_qa.config import (GRAPH_BACKEND, GRAPH_FILE, NEO4J_DATABASE, NEO4J_PASS, NEO4J_URI,
                    NEO4J_USER, REL_TYPES)


def _fact(cond, rel, outgoing, etype, ename, e):
    p = e.get("props") or {}
    return dict(condition=cond, relation=rel, outgoing=outgoing, entity_type=etype, entity=ename,
                evidence=e.get("evidence"), page=e.get("page"), source=e.get("source"),
                dose=p.get("dose"), route=p.get("route"), duration=p.get("duration"),
                frequency=p.get("frequency"), treatment_line=p.get("treatment_line"))


# ---------------- local (graph.json) ----------------
@lru_cache(maxsize=1)
def _load():
    if not os.path.exists(GRAPH_FILE):
        return None
    with open(GRAPH_FILE, encoding="utf-8") as f:
        data = json.load(f)
    nodes = {n["key"]: n for n in data["nodes"]}
    out, inn = {}, {}
    for e in data["edges"]:
        out.setdefault(e["head"], []).append(e)
        inn.setdefault(e["tail"], []).append(e)
    conds = {n["name"]: k for k, n in nodes.items() if n["type"] == "Condition"}
    return nodes, out, inn, conds


def refresh_graph():
    """Drop the cached local graph after rebuilding graph.json."""
    _load.cache_clear()


def _local_search(question, seeds, limit):
    g = _load()
    if not g:
        return []
    nodes, out, inn, conds = g
    ql = question.lower()
    matched = []
    for s in seeds:                                     # conditions found by vector search first
        s = (s or "").strip().lower()
        if s in conds and s not in matched:
            matched.append(s)
    for name in conds:                                  # then conditions named in the question
        if name not in matched and len(name) >= 5 and (name in ql or fuzz.partial_ratio(name, ql) >= 92):
            matched.append(name)
    facts, seen = [], set()
    for name in matched:
        k = conds[name]
        for e in out.get(k, []):
            t = nodes[e["tail"]]
            sig = (name, e["rel"], t["name"], e["chunk_id"], "out")
            if sig not in seen:
                seen.add(sig)
                facts.append(_fact(name, e["rel"], True, t["type"], t["name"], e))
        for e in inn.get(k, []):
            h = nodes[e["head"]]
            sig = (name, e["rel"], h["name"], e["chunk_id"], "in")
            if sig not in seen:
                seen.add(sig)
                facts.append(_fact(name, e["rel"], False, h["type"], h["name"], e))
        if len(facts) >= limit:
            break
    return facts[:limit]


# ---------------- optional Neo4j ----------------
@lru_cache(maxsize=1)
def _driver():
    from neo4j import GraphDatabase
    if not NEO4J_PASS:
        raise RuntimeError("GRAPH_BACKEND=neo4j but NEO4J_URI / NEO4J_USER / NEO4J_PASS are not set")
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS), max_connection_lifetime=200)


def _neo4j_search(question, seeds, limit):
    seeds = sorted({(s or "").lower().strip() for s in seeds if s})
    with _driver().session(database=NEO4J_DATABASE) as s:
        rows = s.run("""
            MATCH (c:Condition)
            WHERE c.name IN $seeds OR (size(c.name) >= 5 AND toLower($q) CONTAINS c.name)
            MATCH (c)-[r]-(e) WHERE type(r) IN $rels
            RETURN c.name AS condition, type(r) AS relation, startNode(r) = c AS outgoing,
                   labels(e)[0] AS entity_type, e.name AS entity, r.evidence AS evidence,
                   r.page AS page, r.source AS source, r.dose AS dose, r.route AS route,
                   r.duration AS duration, r.frequency AS frequency,
                   properties(r)['treatment_line'] AS treatment_line
            LIMIT $limit""", q=question, seeds=seeds, rels=sorted(REL_TYPES), limit=limit)
        return [dict(r) for r in rows]


def graph_search(question, seeds, limit=30):
    if GRAPH_BACKEND == "neo4j":
        return _neo4j_search(question, seeds, limit)
    return _local_search(question, seeds, limit)
