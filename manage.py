"""Single operational CLI backed by reusable pipeline functions."""
import argparse

from icmr_qa.pipeline import ICMRPipeline


def _parser():
    parser = argparse.ArgumentParser(description="Manage the ICMR Q&A ingestion and retrieval pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("download", help="download the configured ICMR workflow PDFs")
    commands.add_parser("inspect-pdfs", help="check PDF text and workflow headers")
    commands.add_parser("parse-pdfs", help="convert PDFs into structured chunks")
    commands.add_parser("index-vectors", help="embed chunks and rebuild the vector index")

    extract = commands.add_parser("extract-kg", help="extract grounded graph triples using Groq")
    extract.add_argument("--limit", type=int, default=0, help="process only the first N chunks")
    extract.add_argument("--reset", action="store_true", help="clear prior triples and progress")

    commands.add_parser("graph-build", help="build the local graph JSON")
    graph_load = commands.add_parser("graph-load", help="load the graph into Neo4j")
    graph_load.add_argument("--wipe", action="store_true", help="clear the configured Neo4j database first")
    commands.add_parser("check", help="check configured API and database connections")

    graph_export = commands.add_parser("graph-export", help="export an interactive local graph HTML page")
    graph_export.add_argument("--term", default="", help="focus the graph on a condition name")

    commands.add_parser("keepalive", help="ping configured cloud databases")
    sqlite_import = commands.add_parser("sqlite-import", help="convert a legacy SQLite chunks table to JSONL")
    sqlite_import.add_argument("database")
    sqlite_import.add_argument("--table", default=None)

    evaluate = commands.add_parser("evaluate", help="run the curated retrieval benchmark")
    evaluate.add_argument("--limit", type=int, default=5, help="retrieval passages per question")
    evaluate.add_argument("--answers", action="store_true", help="also call Groq and check generated answers")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    pipeline = ICMRPipeline()
    command = args.command

    if command == "download":
        pipeline.download()
    elif command == "inspect-pdfs":
        pipeline.inspect_pdfs()
    elif command == "parse-pdfs":
        pipeline.parse_pdfs()
    elif command == "index-vectors":
        pipeline.index_vectors()
    elif command == "extract-kg":
        pipeline.extract_knowledge_graph(args.limit, args.reset)
    elif command == "graph-build":
        pipeline.build_local_graph()
    elif command == "graph-load":
        pipeline.load_neo4j(args.wipe)
    elif command == "check":
        pipeline.check_connections()
    elif command == "graph-export":
        pipeline.export_graph(args.term)
    elif command == "keepalive":
        pipeline.keepalive()
    elif command == "sqlite-import":
        pipeline.import_sqlite_chunks(args.database, args.table)
    elif command == "evaluate":
        report = pipeline.evaluate(args.limit, args.answers)
        if args.answers:
            for mode, stats in report.items():
                print(f"{mode}: {stats['passed']}/{stats['total']} generated answers contain all expected terms")
                for row in stats["rows"]:
                    print(("PASS" if row["passed"] else "FAIL"), "|", mode, "|", row["question"])
        else:
            for mode, stats in report["totals"].items():
                print(f"{mode}: keyword coverage {stats['keyword_coverage']:.0%}; "
                      f"complete matches {stats['complete']}/{report['question_count']}; "
                      f"mean retrieval time {stats['mean_seconds']:.2f}s")
            for row in report["rows"]:
                print(f"{row['question']} | vector {row['vector_terms']} | hybrid {row['hybrid_terms']}")


if __name__ == "__main__":
    main()
