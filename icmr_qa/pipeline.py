"""Reusable facade for the document-to-search indexing workflow."""


class ICMRPipeline:
    """Coordinate import-safe pipeline operations from Python applications."""

    def download(self):
        from icmr_qa.download_pdfs import download_pdfs
        return download_pdfs()

    def ingest_pdfs(self, files):
        from icmr_qa.ingestion import ingest_uploaded_pdfs
        return ingest_uploaded_pdfs(files)

    def rebuild_pdf_library(self):
        from icmr_qa.ingestion import rebuild_pdf_library
        return rebuild_pdf_library()

    def refresh_graph(self):
        from icmr_qa.ingestion import refresh_graph_index
        return refresh_graph_index()

    def inspect_pdfs(self):
        from icmr_qa.inspect_pdfs import inspect_pdfs
        return inspect_pdfs()

    def parse_pdfs(self):
        from icmr_qa.parse_pdfs import parse_pdfs
        return parse_pdfs()

    def index_vectors(self):
        from icmr_qa.index_vectors import index_vectors
        return index_vectors()

    def extract_knowledge_graph(self, limit=0, reset=False):
        from icmr_qa.extract_kg import extract_kg
        return extract_kg(limit=limit, reset=reset)

    def build_local_graph(self):
        from icmr_qa.build_graph import build_graph
        return build_graph()

    def load_neo4j(self, wipe=False):
        from icmr_qa.load_neo4j import load_graph
        return load_graph(wipe=wipe)

    def check_connections(self):
        from icmr_qa.check_connections import check_connections
        return check_connections()

    def export_graph(self, term=""):
        from icmr_qa.export_graph_html import export_graph_html
        return export_graph_html(term)

    def keepalive(self):
        from icmr_qa.keepalive import keepalive
        return keepalive()

    def import_sqlite_chunks(self, database, table=None):
        from icmr_qa.sqlite_to_jsonl import sqlite_to_jsonl
        return sqlite_to_jsonl(database, table)

    def evaluate(self, limit=5, answers=False):
        from icmr_qa.evaluation import run_answer_evaluation, run_retrieval_evaluation
        if answers:
            return run_answer_evaluation(limit)
        return run_retrieval_evaluation(limit)
