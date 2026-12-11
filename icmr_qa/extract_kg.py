"""LLM triple extraction (Groq). Grounded: every triple needs a verbatim evidence quote.
Resumable: python manage.py extract-kg --limit 20 (pilot) | python manage.py extract-kg"""
import hashlib
import json
import os
import time
from rapidfuzz import fuzz
from groq import Groq
from icmr_qa.config import GROQ_API_KEY, GROQ_MODEL
from icmr_qa.errors import UserFacingError, groq_error

from icmr_qa.config import (CHUNKS_FILE, DONE_FILE, NODE_LABELS,
                    REL_TYPES, TRIPLES_FILE, VALID_RELATION_PAIRS)

SYSTEM_PROMPT = """
You extract a medical knowledge graph ONLY from the supplied ICMR source text.
Do not use outside medical knowledge and do not infer unstated relationships.
Return one JSON object: {"triples":[...]}.
Each triple must contain: head_type, head, rel, tail_type, tail, props, evidence.
Allowed node types: Condition, Symptom, Investigation, Drug, Procedure,
Complication, RiskFactor, CareLevel.
Allowed relationships: PRESENTS_WITH, DIAGNOSED_BY, TREATED_WITH, MANAGED_BY,
HAS_COMPLICATION, HAS_RISK_FACTOR, REFER_TO, CONTRAINDICATED_IN.
Allowed directions:
Condition-PRESENTS_WITH-Symptom; Condition-DIAGNOSED_BY-Investigation;
Condition-TREATED_WITH-Drug; Condition-MANAGED_BY-Procedure;
Condition-HAS_COMPLICATION-Complication; Condition-HAS_RISK_FACTOR-RiskFactor;
Condition-REFER_TO-CareLevel; Drug-CONTRAINDICATED_IN-Condition;
Procedure-CONTRAINDICATED_IN-Condition.
Names must be short, lowercase and canonical. When the text is about the supplied
Condition, use that exact condition name as the Condition.
Use an empty object for props if no attributes are explicitly stated.
For drug/procedure details, props may contain dose, route, duration, frequency,
treatment_line or context only when explicitly present.
For REFER_TO, put the referral reason in props.context.
Evidence must be a short verbatim quote copied from the supplied source text.
Do not treat every mention as a causal or treatment relationship.
If no grounded triple exists, return {"triples":[]}.
Return JSON only.
"""


def load_jsonl(path):
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def norm(text):
    return " ".join(str(text).split()).casefold()


def valid_triple(item, source_text):
    if not isinstance(item, dict):
        return False
    req = ("head_type", "head", "rel", "tail_type", "tail", "props", "evidence")
    if any(k not in item for k in req):
        return False
    if item["head_type"] not in NODE_LABELS or item["tail_type"] not in NODE_LABELS:
        return False
    if item["rel"] not in REL_TYPES:
        return False
    if (item["head_type"], item["rel"], item["tail_type"]) not in VALID_RELATION_PAIRS:
        return False
    if not isinstance(item["head"], str) or not item["head"].strip():
        return False
    if not isinstance(item["tail"], str) or not item["tail"].strip():
        return False
    if not isinstance(item["props"], dict) or not isinstance(item["evidence"], str):
        return False
    src, ev = norm(source_text), norm(item["evidence"])
    if len(ev) < 8 or ev not in src:              # evidence must be a verbatim quote
        return False
    if fuzz.partial_ratio(norm(item["tail"]), src) < 80:   # tail must appear in the text
        return False
    return True


def canon(item, chunk):
    """Lowercase names and force the chunk's own condition name for Condition nodes."""
    item["head"], item["tail"] = norm(item["head"]), norm(item["tail"])
    cond = norm(chunk.get("condition", ""))
    for side in ("head", "tail"):
        if item[f"{side}_type"] == "Condition" and cond and fuzz.ratio(item[side], cond) >= 85:
            item[side] = cond


def stable_key(item):
    parts = [item.get(k, "") for k in ("head_type", "head", "rel", "tail_type", "tail", "chunk_id")]
    return hashlib.sha256("|".join(map(str, parts)).casefold().encode()).hexdigest()


def call_groq(client, chunk):
    user = (f"Specialty: {chunk.get('specialty')}\nCondition: {chunk.get('condition')}\n"
            f"ICD: {chunk.get('icd')}\nSection: {chunk.get('section')}\nPage: {chunk.get('page')}\n\n"
            f"SOURCE TEXT:\n{chunk['text']}\n\nReturn the JSON object.")
    last = None
    for attempt in range(5):
        try:
            r = client.chat.completions.create(
                model=GROQ_MODEL, temperature=0, max_tokens=4000,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": user}])
            content = r.choices[0].message.content
            if not isinstance(content, str):
                raise ValueError("empty/non-text content")
            return json.loads(content)
        except Exception as exc:
            last = exc
            if getattr(exc, "status_code", None) in (401, 402, 403, 429):
                raise
            time.sleep(2 ** attempt)
    raise last

def extract_kg(limit=0, reset=False):
    if not GROQ_API_KEY:
        raise UserFacingError("groq_key_missing", 503, "Groq is not configured (HTTP 503).",
                              "Set GROQ_API_KEY in .env or Streamlit Secrets, then restart the app.")
    if reset:
        for p in (TRIPLES_FILE, DONE_FILE):
            if os.path.exists(p):
                os.remove(p)

    client = Groq(api_key=GROQ_API_KEY)
    chunks = load_jsonl(CHUNKS_FILE)
    if limit:
        chunks = chunks[:limit]

    done = set(open(DONE_FILE).read().split()) if os.path.exists(DONE_FILE) else set()
    seen = {stable_key(t) for t in load_jsonl(TRIPLES_FILE)} if os.path.exists(TRIPLES_FILE) else set()
    print(f"Chunks: {len(chunks)} | already done: {len(done)}")
    failed_chunks = []
    provider_error = None

    for i, chunk in enumerate(chunks, 1):
        cid = chunk["chunk_id"]
        if cid in done:
            continue
        try:
            result = call_groq(client, chunk)
            extracted = result.get("triples", [])
            if not isinstance(extracted, list):
                raise ValueError("'triples' must be a list")
            additions = []
            for item in extracted:
                if not valid_triple(item, chunk["text"]):
                    continue
                canon(item, chunk)
                item.update(chunk_id=cid, specialty=chunk.get("specialty"),
                            condition=chunk.get("condition"), icd=chunk.get("icd"),
                            page=chunk.get("page"), source=chunk.get("source"))
                k = stable_key(item)
                if k not in seen:
                    seen.add(k)
                    additions.append(item)
            with open(TRIPLES_FILE, "a", encoding="utf-8") as f:
                for t in additions:
                    f.write(json.dumps(t, ensure_ascii=False) + "\n")
            with open(DONE_FILE, "a") as f:
                f.write(cid + "\n")
            done.add(cid)
            print(f"[{i}/{len(chunks)}] {cid}: {len(additions)} triples")
            time.sleep(0.25)
        except Exception as exc:
            mapped = groq_error(exc)
            print(f"FAILED {cid}: {mapped.message} (will retry on next run)")
            failed_chunks.append(cid)
            if mapped.code.startswith("groq_") and mapped.code != "groq_request_failed":
                provider_error = mapped.as_dict()
                if mapped.status_code in (401, 402, 403, 429):
                    break
            time.sleep(2)
    print(f"Done. unique triples: {len(seen)}")
    return {"triples": len(seen), "failed_chunks": failed_chunks, "provider_error": provider_error}
