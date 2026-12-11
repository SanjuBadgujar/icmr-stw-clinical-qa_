"""PDF -> structure-aware chunks (data/chunks.jsonl).

Method: split every page at 'Standard Treatment Workflow' headers (one condition per segment),
then split each condition at its uppercase section headings, then window long sections
(1400 chars, 180 overlap). Every chunk gets a context header: [condition | section | ICD].
Image-only pages fall back to RapidOCR if it is installed."""
import glob
import hashlib
import json
import os
import random
import re

import pymupdf

from icmr_qa.config import CHUNKS_FILE, PDF_DIR

CHUNK_SIZE, CHUNK_OVERLAP, MIN_CHARS = 1400, 180, 60

SECTION_KEYS = (
    "WHEN TO SUSPECT", "EVALUATION", "INVESTIGATION", "TREATMENT", "MANAGEMENT",
    "REFER", "FOLLOW UP", "COMPLICATION", "PREVENTION", "NUTRITION", "DIAGNOSIS",
    "RISK", "CRITERIA", "CLASSIFICATION", "WHAT IS", "DRUG", "SYMPTOMS", "CAUSES",
    "MONITORING", "PROGNOSIS",
)
SKIP_SECTIONS = ("REFERENCE", "ABBREVIATION")
ICD_RE = re.compile(r"\bICD\s*[- ]?\s*(?:10|11)\s*[:\- ]?\s*([A-Z0-9][A-Z0-9.\-]*)", re.I)
HDR_SPLIT = re.compile(r"(?=Standard Treatment Workflow)", re.I)
IGNORE = ("standard treatment", "management of", "department of health",
          "ministry", "government of india", "icd", "workflow")

_ocr = None
_ocr_warned = False


def ocr_page(page):
    """OCR fallback for image-only pages (needs rapidocr-onnxruntime + pillow)."""
    global _ocr, _ocr_warned
    try:
        import numpy as np
        from PIL import Image
        if _ocr is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr = RapidOCR()
    except ImportError:
        if not _ocr_warned:
            print("  (OCR not installed; image-only pages will be skipped)")
            _ocr_warned = True
        return ""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    result, _ = _ocr(np.array(img))
    if not result:
        return ""
    return "\n".join(str(r[1]) for r in result if len(r) >= 2 and r[1]).strip()


def page_text(page):
    blocks = [b for b in page.get_text("blocks", sort=True) if b[6] == 0]   # text blocks only
    text = "\n".join(b[4].strip() for b in blocks if b[4].strip())
    if len(text) < 80:
        text = ocr_page(page) or text
    return text


def parse_header(seg):
    m = ICD_RE.search(seg)
    if not m or m.start() > 400:          # header codes sit near the top of a segment
        return None
    lines = [l.strip() for l in seg[:m.start()].splitlines() if l.strip()]
    cands = [l for l in lines if len(l) > 2 and not any(w in l.lower() for w in IGNORE)]
    if not cands:
        return None
    return cands[-1].strip(" :-").lower(), m.group(1).rstrip("."), m.end()


def split_sections(text):
    sections, cur, buf = [], "GENERAL", []
    for line in text.splitlines():
        v = line.strip()
        if v.isupper() and 3 < len(v) < 80 and any(k in v for k in SECTION_KEYS):
            if buf:
                sections.append((cur, "\n".join(buf)))
            cur, buf = v, []
        else:
            buf.append(line)
    if buf:
        sections.append((cur, "\n".join(buf)))
    return sections


def make_windows(text):
    text = re.sub(r"[ \t]+", " ", text).strip()
    if len(text) <= CHUNK_SIZE:
        return [text] if text else []
    out, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            sp = text.rfind(" ", start, end)
            if sp > start:
                end = sp
        piece = text[start:end].strip()
        if piece:
            out.append(piece)
        if end >= len(text):
            break
        start = max(end - CHUNK_OVERLAP, start + 1)
    return out


def parse_pdfs():
    pdfs = sorted(glob.glob(os.path.join(PDF_DIR, "*.pdf")))
    if not pdfs:
        raise RuntimeError(f"No PDFs in {PDF_DIR}. Run: python manage.py download, or copy PDFs there.")
    chunks, seen = [], set()
    for pdf in pdfs:
        specialty = os.path.splitext(os.path.basename(pdf))[0].lower()
        doc = pymupdf.open(pdf)
        cond, icd, conds, before = None, "", [], len(chunks)
        try:
            for pno, page in enumerate(doc, 1):
                for seg in HDR_SPLIT.split(page_text(page)):
                    if not seg.strip():
                        continue
                    h = parse_header(seg)
                    if h:
                        cond, icd, end = h
                        seg = seg[end:]            # drop title/ICD header lines from the body
                        if cond not in conds:
                            conds.append(cond)
                    if cond is None:          # front matter before the first STW
                        continue
                    for sec, body in split_sections(seg):
                        if any(x in sec for x in SKIP_SECTIONS) or len(body.strip()) < MIN_CHARS:
                            continue
                        for w in make_windows(body):
                            key = hashlib.sha1((cond + w).encode("utf-8")).hexdigest()
                            if key in seen:
                                continue
                            seen.add(key)
                            chunks.append(dict(
                                chunk_id=f"{specialty}_p{pno}_{key[:8]}",
                                text=f"[{cond} | {sec} | ICD: {icd}]\n{w}",
                                specialty=specialty, condition=cond, icd=icd,
                                section=sec, page=pno, source=os.path.basename(pdf)))
        finally:
            doc.close()
        n = len(chunks) - before
        print(f"{specialty}: {n} chunks, {len(conds)} conditions -> {conds[:12]}")
        if n == 0:
            print("  WARNING: no chunks. Run 'python manage.py inspect-pdfs'; STW headers / ICD lines may not be extractable.")

    if not chunks:
        raise RuntimeError("No chunks produced")
    os.makedirs(os.path.dirname(CHUNKS_FILE), exist_ok=True)
    with open(CHUNKS_FILE, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    L = [len(c["text"]) for c in chunks]
    print(f"\ntotal {len(chunks)} chunks | chars min/avg/max = {min(L)}/{sum(L) // len(L)}/{max(L)}")
    for c in random.sample(chunks, min(3, len(chunks))):
        print("\n----", c["chunk_id"], "\n", c["text"][:500])
    return chunks
