"""Reusable keepalive operation for configured cloud databases."""
from icmr_qa.config import GRAPH_BACKEND, NEO4J_DATABASE, NEO4J_PASS, NEO4J_URI, NEO4J_USER, PG_TABLE, VECTOR_BACKEND


def keepalive():
    result = {}
    if VECTOR_BACKEND == "pgvector":
        from icmr_qa import vector_store
        with vector_store._pg_connect() as connection:
            cursor = connection.cursor()
            cursor.execute(f"SELECT count(*) FROM {PG_TABLE}")
            result["supabase_rows"] = cursor.fetchone()[0]
            print("supabase rows:", result["supabase_rows"])

    if GRAPH_BACKEND == "neo4j" and NEO4J_PASS:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
        try:
            with driver.session(database=NEO4J_DATABASE) as session:
                result["neo4j_nodes"] = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
                print("neo4j nodes:", result["neo4j_nodes"])
        finally:
            driver.close()
    print("alive")
    return result
