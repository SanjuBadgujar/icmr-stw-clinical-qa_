"""Reusable function to load the knowledge graph into Neo4j (AuraDB Free or local).
Batched with UNWIND, so it is fast even over the internet.
Then set GRAPH_BACKEND=neo4j (in .env and in your deployment secrets)."""
import json
import os

from neo4j import GraphDatabase

from icmr_qa.config import (CHUNKS_FILE, NEO4J_DATABASE, NEO4J_PASS, NEO4J_URI, NEO4J_USER,
                    NODE_LABELS, REL_TYPES, TRIPLES_FILE, VALID_RELATION_PAIRS)

BATCH = 500


def read_jsonl(path):
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def valid(t):
    if t.get("head_type") not in NODE_LABELS or t.get("tail_type") not in NODE_LABELS:
        return False
    if t.get("rel") not in REL_TYPES:
        return False
    if (t["head_type"], t["rel"], t["tail_type"]) not in VALID_RELATION_PAIRS:
        return False
    return bool(str(t.get("head", "")).strip() and str(t.get("tail", "")).strip() and t.get("chunk_id"))


def run_batches(session, query, rows):
    for i in range(0, len(rows), BATCH):
        session.run(query, rows=rows[i:i + BATCH]).consume()


def load_graph(wipe=False):
    if not NEO4J_PASS:
        raise RuntimeError("Set NEO4J_URI / NEO4J_USER / NEO4J_PASS in .env")
    chunks, triples = read_jsonl(CHUNKS_FILE), read_jsonl(TRIPLES_FILE)
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
    try:
        driver.verify_connectivity()
        with driver.session(database=NEO4J_DATABASE) as s:
            if wipe:
                s.run("MATCH (n) DETACH DELETE n").consume()
            for lb in sorted(NODE_LABELS - {"Chunk"}):
                s.run(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{lb}) REQUIRE n.name IS UNIQUE").consume()
            s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:Chunk) REQUIRE n.id IS UNIQUE").consume()

            # 1) chunk nodes (+ specialty)
            run_batches(s, """
                UNWIND $rows AS r
                MERGE (k:Chunk {id: r.id})
                SET k.text = r.text, k.page = r.page, k.source = r.source,
                    k.specialty = r.sp, k.condition = r.cond, k.icd = r.icd
                MERGE (sp:Specialty {name: r.sp})
                MERGE (k)-[:BELONGS_TO]->(sp)""",
                [dict(id=c["chunk_id"], text=c["text"], page=c.get("page"), source=c.get("source"),
                      sp=c.get("specialty") or "unknown", cond=(c.get("condition") or "").lower(),
                      icd=c.get("icd")) for c in chunks])

            # 2) one Condition node per condition, linked to its specialty
            conds = {}
            for c in chunks:
                name = (c.get("condition") or "").strip().lower()
                if name:
                    conds[name] = dict(name=name, icd=c.get("icd"), sp=c.get("specialty") or "unknown")
            run_batches(s, """
                UNWIND $rows AS r
                MERGE (cn:Condition {name: r.name})
                SET cn.icd = r.icd, cn.specialty = r.sp
                MERGE (sp:Specialty {name: r.sp})
                MERGE (cn)-[:BELONGS_TO]->(sp)""", list(conds.values()))

            # 3) condition -> chunk provenance
            run_batches(s, """
                UNWIND $rows AS r
                MATCH (cn:Condition {name: r.name})
                MATCH (k:Chunk {id: r.id})
                MERGE (cn)-[:SUPPORTED_BY]->(k)""",
                [dict(name=c["condition"].strip().lower(), id=c["chunk_id"])
                 for c in chunks if c.get("condition")])

            # 4) triples, grouped by (head type, relation, tail type): labels cannot be parameters,
            #    so each group gets its own query, built only from allow-listed names
            groups, bad = {}, 0
            for t in triples:
                if not valid(t):
                    bad += 1
                    continue
                props = t.get("props") if isinstance(t.get("props"), dict) else {}
                groups.setdefault((t["head_type"], t["rel"], t["tail_type"]), []).append(dict(
                    head=t["head"].strip().lower(), tail=t["tail"].strip().lower(), cid=t["chunk_id"],
                    ev=t.get("evidence", ""), page=t.get("page"), src=t.get("source"),
                    props={str(k): str(v) for k, v in props.items() if v is not None}))
            ok = 0
            for (ht, rel, tt), rows in groups.items():
                run_batches(s, f"""
                    UNWIND $rows AS r
                    MERGE (h:{ht} {{name: r.head}})
                    MERGE (x:{tt} {{name: r.tail}})
                    MERGE (h)-[e:{rel} {{chunk_id: r.cid}}]->(x)
                    SET e.evidence = r.ev, e.page = r.page, e.source = r.src
                    SET e += r.props
                    WITH h, x, r
                    MATCH (k:Chunk {{id: r.cid}})
                    MERGE (h)-[:SUPPORTED_BY]->(k)
                    MERGE (x)-[:SUPPORTED_BY]->(k)""", rows)
                ok += len(rows)

            print(f"chunks: {len(chunks)} | conditions: {len(conds)} | relationships loaded: {ok} | rejected: {bad}")
            for r in s.run("MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS c ORDER BY c DESC"):
                print("NODE", r["l"], r["c"])
            for r in s.run("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c ORDER BY c DESC"):
                print("REL", r["t"], r["c"])
    finally:
        driver.close()
