"""Offline integration check for PDF parsing, indexing, and graph retrieval."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pymupdf


ROOT = Path(__file__).resolve().parents[1]


def _run(data_dir, env_extra, *args):
    env = dict(os.environ, DATA_DIR=str(data_dir), FAKE_EMBED="1", GRAPH_BACKEND="local", REDIS_URL="", **env_extra)
    result = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(
            f"Command failed: {' '.join(args)}\nstdout:\n{result.stdout[-1200:]}\nstderr:\n{result.stderr[-2000:]}"
        )
    return result.stdout


def test_pipeline_smoke(tmp_path):
    data_dir = tmp_path / "data"
    pdf_dir = data_dir / "pdfs"
    pdf_dir.mkdir(parents=True)

    # Build a tiny STW PDF with two conditions and ICD-10/11 headers.
    lines = [
        (60, "Standard Treatment Workflow (STW)"), (74, "for the Management of"),
        (88, "ACUTE KIDNEY INJURY"), (102, "ICD-11-GB60"), (130, "TREATMENT"),
        (144, "Hyperkalemia: give 10 ml of 10% calcium gluconate intravenously over 10 minutes with ECG monitoring."),
        (158, "Refer to a tertiary centre if urine output remains low despite fluid resuscitation."),
        (330, "Standard Treatment Workflow (STW)"), (344, "CHRONIC KIDNEY DISEASE"),
        (358, "ICD-10-N18"), (386, "EVALUATION"),
        (400, "Check serum creatinine and urine albumin creatinine ratio at diagnosis and every year."),
    ]
    document = pymupdf.open()
    page = document.new_page()
    for y, text in lines:
        page.insert_text((50, y), text, fontsize=9)
    document.save(pdf_dir / "nephrology.pdf")
    document.close()

    _run(data_dir, {}, "manage.py", "parse-pdfs")
    with (data_dir / "chunks.jsonl").open(encoding="utf-8") as source:
        chunks = [json.loads(line) for line in source if line.strip()]
    conditions = {chunk["condition"] for chunk in chunks}
    assert conditions == {"acute kidney injury", "chronic kidney disease"}
    assert {chunk["icd"] for chunk in chunks} == {"GB60", "N18"}

    aki = next(chunk for chunk in chunks if chunk["condition"] == "acute kidney injury" and "calcium" in chunk["text"])
    triples = [
        dict(head_type="Condition", head="acute kidney injury", rel="TREATED_WITH", tail_type="Drug",
             tail="calcium gluconate", props={"dose": "10 ml of 10%", "route": "intravenous"},
             evidence="give 10 ml of 10% calcium gluconate intravenously", chunk_id=aki["chunk_id"],
             page=aki["page"], source=aki["source"], specialty="nephrology",
             condition="acute kidney injury", icd="GB60"),
        dict(head_type="Condition", head="acute kidney injury", rel="REFER_TO", tail_type="CareLevel",
             tail="tertiary centre", props={"context": "low urine output despite fluids"},
             evidence="Refer to a tertiary centre if urine output remains low", chunk_id=aki["chunk_id"],
             page=aki["page"], source=aki["source"], specialty="nephrology",
             condition="acute kidney injury", icd="GB60"),
    ]
    with (data_dir / "triples.jsonl").open("w", encoding="utf-8") as output:
        for triple in triples:
            output.write(json.dumps(triple) + "\n")
    _run(data_dir, {}, "manage.py", "graph-build")

    from icmr_qa import extract_kg

    valid = dict(head_type="Condition", head="Acute Kidney Injury ", rel="TREATED_WITH", tail_type="Drug",
                 tail="Calcium Gluconate", props={}, evidence="10 ml of 10% calcium gluconate intravenously")
    invalid_evidence = dict(valid, evidence="this sentence is not in the text at all")
    invalid_direction = dict(valid, head_type="Drug", tail_type="Condition")
    assert extract_kg.valid_triple(valid, aki["text"])
    assert not extract_kg.valid_triple(invalid_evidence, aki["text"])
    assert not extract_kg.valid_triple(invalid_direction, aki["text"])
    extract_kg.canon(valid, aki)
    assert valid["head"] == "acute kidney injury" and valid["tail"] == "calcium gluconate"

    for backend in ("qdrant", "numpy"):
        extra = {"VECTOR_BACKEND": backend}
        indexed = _run(data_dir, extra, "manage.py", "index-vectors")
        assert "match: True" in indexed
        code = (
            "from icmr_qa.retrieve import hybrid_retrieve;"
            "r=hybrid_retrieve('treatment of hyperkalemia with calcium gluconate',3);"
            "print('TOP',r['vector_results'][0]['condition']);"
            "print('GRAPH',sorted({g['entity'] for g in r['graph_results']}))"
        )
        result = _run(data_dir, extra, "-c", code)
        assert "TOP acute kidney injury" in result
        assert "calcium gluconate" in result

    _run(data_dir, {}, "manage.py", "graph-export", "--term", "kidney")
