"""Reusable external-service checks."""
from icmr_qa.config import (GROQ_API_KEY, GRAPH_BACKEND, NEO4J_DATABASE, NEO4J_PASS, NEO4J_URI, NEO4J_USER,
                    PG_TABLE, SUPABASE_DB_URL, VECTOR_BACKEND)


def check_connections():
    results = []

    def report(name, ok, message=""):
        results.append({"name": name, "ok": bool(ok), "message": message})
        print(("[ OK ] " if ok else "[FAIL] ") + name + (f" - {message}" if message else ""))

    print(f"VECTOR_BACKEND={VECTOR_BACKEND}  GRAPH_BACKEND={GRAPH_BACKEND}\n")
    report("Groq key set", bool(GROQ_API_KEY), "" if GROQ_API_KEY else "set GROQ_API_KEY")

    if VECTOR_BACKEND == "pgvector":
        try:
            import vector_store
            with vector_store._pg_connect() as connection:
                cursor = connection.cursor()
                cursor.execute("SELECT extname FROM pg_extension WHERE extname='vector'")
                has_extension = cursor.fetchone() is not None
                cursor.execute("SELECT to_regclass(%s)", (PG_TABLE,))
                has_table = cursor.fetchone()[0] is not None
                count = None
                if has_table:
                    cursor.execute(f"SELECT count(*) FROM {PG_TABLE}")
                    count = cursor.fetchone()[0]
            report("Supabase / Postgres connection", True)
            report("pgvector extension", has_extension, "" if has_extension else "enable vector or run indexing")
            report(f"table {PG_TABLE}", has_table, f"{count} rows" if has_table else "run the index command")
        except Exception as exc:
            message = str(exc).lower()
            hint = ""
            if "network is unreachable" in message or "could not translate" in message or "name or service" in message:
                hint = " -> use the Session pooler host ending in pooler.supabase.com"
            elif "password" in message or "authentication" in message:
                hint = " -> check the database password and pooler username"
            report("Supabase / Postgres connection", False, str(exc).strip()[:200] + hint)

    if GRAPH_BACKEND == "neo4j":
        driver = None
        try:
            from neo4j import GraphDatabase
            driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
            driver.verify_connectivity()
            with driver.session(database=NEO4J_DATABASE) as session:
                count = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
            report("Neo4j connection", True, f"{count} nodes")
        except Exception as exc:
            report("Neo4j connection", False, str(exc).strip()[:200])
        finally:
            if driver is not None:
                driver.close()

    ok = all(result["ok"] for result in results)
    print("\nALL GOOD" if ok else "\nFix the [FAIL] lines above, then re-run.")
    return {"ok": ok, "checks": results}
