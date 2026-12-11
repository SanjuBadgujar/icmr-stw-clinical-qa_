"""Reusable PDF health check."""
import glob
import os
import re

import pymupdf

from icmr_qa.config import PDF_DIR


def inspect_pdfs():
    reports = []
    for pdf in sorted(glob.glob(os.path.join(PDF_DIR, "*.pdf"))):
        document = pymupdf.open(pdf)
        try:
            texts = [page.get_text() for page in document]
            report = {
                "file": os.path.basename(pdf),
                "pages": len(document),
                "low_text_pages": sum(len(text.strip()) < 200 for text in texts),
                "icd_mentions": sum(len(re.findall(r"ICD\s*-?\s*1[01]", text, re.I)) for text in texts),
                "stw_headers": sum(text.count("Standard Treatment Workflow") for text in texts),
            }
            reports.append(report)
            print(f"{report['file']}: {report['pages']} pages | low-text pages: {report['low_text_pages']} | "
                  f"'Standard Treatment Workflow' headers: {report['stw_headers']} | ICD mentions: {report['icd_mentions']}")
        finally:
            document.close()
    print("\nIf low-text pages are many, install OCR: pip install rapidocr-onnxruntime pillow (parse uses it automatically).")
    return reports
