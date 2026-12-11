"""Reusable converter for legacy chunk databases."""
import hashlib
import json
import os
import sqlite3

from icmr_qa.config import CHUNKS_FILE


def _pick(row, *names):
    for name in names:
        if row.get(name) not in (None, ""):
            return row[name]
    return None


def sqlite_to_jsonl(database, table=None):
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    try:
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        if not tables:
            raise ValueError("The SQLite database contains no user tables")
        table = table or tables[0]
        if table not in tables:
            raise ValueError(f"table must be one of {tables}")
        quoted_table = '"' + table.replace('"', '""') + '"'
        rows = [dict(row) for row in connection.execute(f"SELECT * FROM {quoted_table}")]
    finally:
        connection.close()

    count = 0
    os.makedirs(os.path.dirname(CHUNKS_FILE) or ".", exist_ok=True)
    with open(CHUNKS_FILE, "w", encoding="utf-8") as output:
        for row in rows:
            text = _pick(row, "text", "content", "chunk", "chunk_text")
            if not text:
                continue
            chunk_id = str(_pick(row, "chunk_id", "id") or hashlib.md5(text.encode()).hexdigest()[:12])
            chunk = dict(
                chunk_id=chunk_id, text=text,
                specialty=str(_pick(row, "specialty") or "unknown").lower(),
                condition=str(_pick(row, "condition", "title") or "unknown").strip().lower(),
                icd=str(_pick(row, "icd") or ""), section=str(_pick(row, "section") or "GENERAL"),
                page=_pick(row, "page", "page_no"), source=_pick(row, "source", "file", "filename"),
            )
            output.write(json.dumps(chunk, ensure_ascii=False) + "\n")
            count += 1
    print(f"wrote {count} chunks to {CHUNKS_FILE}")
    return count
