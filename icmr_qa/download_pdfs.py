"""Download ICMR STW PDFs. If a link fails, download manually from
https://www.icmr.gov.in/standard-treatment-workflows-stws and save as data/pdfs/<specialty>.pdf
(the file name becomes the specialty)."""
import os

import requests

from icmr_qa.config import PDF_DIR

URLS = {
    "cardiology": "https://www.icmr.gov.in/icmrobject/uploads/STWs/1793170714_cardiologyall.pdf",
    "nephrology": "https://www.icmr.gov.in/icmrobject/uploads/STWs/1784807342_nephrology_all.pdf",
    "urology": "https://www.icmr.gov.in/icmrobject/uploads/STWs/1768800256_urology_all.pdf",
}
HEADERS = {"User-Agent": "Mozilla/5.0"}


def download_pdfs():
    os.makedirs(PDF_DIR, exist_ok=True)
    for name, url in URLS.items():
        path = os.path.join(PDF_DIR, f"{name}.pdf")
        if os.path.exists(path) and os.path.getsize(path) > 1000:
            print("Already exists:", path)
            continue
        try:
            r = requests.get(url, headers=HEADERS, timeout=120)
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                raise ValueError("response is not a PDF")
            with open(path, "wb") as f:
                f.write(r.content)
            print("Downloaded:", path, f"({len(r.content) // 1024} KB)")
        except Exception as exc:
            print(f"FAILED {name}: {exc}")
            print("  -> download this PDF manually from the official ICMR STW website.")
