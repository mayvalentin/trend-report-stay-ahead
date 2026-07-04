#!/usr/bin/env python3
"""Ad-hoc verification: PDF downloader module + main.py integration."""
import sys, os, asyncio

PROJECT = "/opt/data/trend-report-stay-ahead"
sys.path.insert(0, PROJECT)

# 1 — Verify imports work cleanly
print("1. Imports...")
from my_actor.pipeline.pdf_downloader import download_pdf_texts, _extract_text, _download_pdf
from my_actor.scrapers.base import TrendReport
print("   OK: all imports succeed")

# 2 — Verify main.py can be parsed (no SyntaxError)
print("2. Parsing main.py...")
import ast
with open(os.path.join(PROJECT, "my_actor", "main.py")) as f:
    ast.parse(f.read())
print("   OK: main.py parses without syntax errors")

# 3 — Verify TrendReport has pdf_text field
print("3. TrendReport.pdf_text...")
r = TrendReport(source_name="t", source_url="x", report_title="y", report_url="z")
assert hasattr(r, "pdf_text"), "pdf_text field missing"
assert r.pdf_text == "", "pdf_text default should be empty string"
print("   OK: pdf_text field exists with default ''")

# 4 — Verify _extract_text rejects garbage
print("4. _extract_text on garbage...")
assert _extract_text(b"not a pdf") == ""
assert _extract_text(b"") == ""
print("   OK: returns '' on invalid input")

# 5 — Verify pass-through mode (no httpx calls)
print("5. Pass-through (download_pdfs=False)...")
reports = [TrendReport(source_name="s", source_url="x", report_title="t", report_url="z",
                        download_url="https://example.com/x.pdf")]
result = asyncio.run(download_pdf_texts(reports, download_pdfs=False))
assert result is reports
assert result[0].pdf_text == ""
print("   OK: pass-through returns unchanged")

# 6 — Verify skip when no download_url
print("6. Skip reports without download_url...")
reports2 = [TrendReport(source_name="s", source_url="x", report_title="t", report_url="z",
                         download_url=None)]
result2 = asyncio.run(download_pdf_texts(reports2, download_pdfs=True))
assert result2[0].pdf_text == ""
print("   OK: skipped, no crash")

print("\n=== ALL VERIFICATIONS PASSED ===")