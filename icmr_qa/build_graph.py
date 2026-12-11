"""triples.jsonl + chunks.jsonl -> data/graph.json (the free, deployable knowledge graph)."""
import json
import os

from icmr_qa.config import CHUNKS_FILE, GRAPH_FILE, TRIPLES_FILE


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def key(t, name):
    return f"{t}:{name}"


def build_graph():
    chunks, triples = read_jsonl(CHUNKS_FILE), read_jsonl(TRIPLES_FILE)
    nodes, edges = {}, {}
    for c in chunks:                                   # every condition becomes a node
        name = (c.get("condition") or "").strip().lower()
        if name:
            nodes[key("Condition", name)] = dict(
                key=key("Condition", name), type="Condition", name=name,
                icd=c.get("icd"), specialty=c.get("specialty"))
    for t in triples:
        hk, tk = key(t["head_type"], t["head"]), key(t["tail_type"], t["tail"])
        for k, typ, nm in ((hk, t["head_type"], t["head"]), (tk, t["tail_type"], t["tail"])):
            nodes.setdefault(k, dict(key=k, type=typ, name=nm))
        edges[(hk, t["rel"], tk, t["chunk_id"])] = dict(
            head=hk, rel=t["rel"], tail=tk, props=t.get("props") or {},
            evidence=t.get("evidence"), page=t.get("page"),
            source=t.get("source"), chunk_id=t["chunk_id"])
    os.makedirs(os.path.dirname(GRAPH_FILE), exist_ok=True)
    with open(GRAPH_FILE, "w", encoding="utf-8") as f:
        json.dump(dict(nodes=list(nodes.values()), edges=list(edges.values())), f, ensure_ascii=False)
    by_type, by_rel = {}, {}
    for n in nodes.values():
        by_type[n["type"]] = by_type.get(n["type"], 0) + 1
    for e in edges.values():
        by_rel[e["rel"]] = by_rel.get(e["rel"], 0) + 1
    print("nodes:", by_type)
    print("edges:", by_rel)
    print("wrote", GRAPH_FILE)
    from icmr_qa.graph_store import refresh_graph
    refresh_graph()
    return {"nodes": len(nodes), "edges": len(edges), "nodes_by_type": by_type, "edges_by_type": by_rel}
