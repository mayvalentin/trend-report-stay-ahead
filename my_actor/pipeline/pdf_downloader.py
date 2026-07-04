"""PDF Downloader: download source PDFs and extract full text.

Downloads PDFs referenced in TrendReport.download_url when downloadPdfs is
enabled, extracts their full text via pypdf, and populates the pdf_text field
so downstream filters (notably interest_filter) can search the complete content.

Placed after scraping and before the noise filter in the main pipeline.
"""

import asyncio
import logging
import io
from pathlib import Path
from typing import Optional

import httpx
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from my_actor.scrapers.base import TrendReport

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────

# Maximum PDF file size to download (10 MB)
MAX_PDF_SIZE_BYTES = 10 * 1024 * 1024

# Per-PDF download timeout (seconds)
PDF_DOWNLOAD_TIMEOUT = 30.0

# Maximum number of PDFs to download concurrently
MAX_CONCURRENT_DOWNLOADS = 5

# Maximum extracted text length per PDF (chars) — full text for downstream analysis
MAX_TEXT_CHARS = 500_000


# ── Core functions ─────────────────────────────────────────────────────────────


async def _download_pdf(
    client: httpx.AsyncClient,
    url: str,
) -> Optional[bytes]:
    """Download a single PDF from a URL.

    Args:
        client: Shared httpx async client.
        url: The PDF URL to download.

    Returns:
        PDF content as bytes, or None on any failure.
    """
    try:
        response = await client.get(
            url,
            timeout=PDF_DOWNLOAD_TIMEOUT,
            follow_redirects=True,
        )
        response.raise_for_status()

        # Check size before reading full body
        content_length = response.headers.get("content-length")
        if content_length and int(content_length) > MAX_PDF_SIZE_BYTES:
            logger.warning(
                f"PDF too large ({int(content_length)} bytes), skipping: {url}"
            )
            return None

        content = response.content

        # Post-read size check (if no content-length header)
        if len(content) > MAX_PDF_SIZE_BYTES:
            logger.warning(
                f"PDF too large ({len(content)} bytes), skipping: {url}"
            )
            return None

        return content

    except httpx.TimeoutException:
        logger.warning(f"PDF download timed out ({PDF_DOWNLOAD_TIMEOUT}s): {url}")
        return None
    except httpx.HTTPStatusError as e:
        logger.warning(f"PDF download HTTP {e.response.status_code}: {url}")
        return None
    except httpx.RequestError as e:
        logger.warning(f"PDF download request error: {e} — {url}")
        return None
    except Exception as e:
        logger.warning(f"PDF download unexpected error: {type(e).__name__}: {e} — {url}")
        return None


def _extract_text(pdf_bytes: bytes) -> str:
    """Extract full text from PDF bytes using pypdf.

    Args:
        pdf_bytes: Raw PDF file content.

    Returns:
        Extracted text, truncated to MAX_TEXT_CHARS.
        Returns empty string on any extraction failure.
    """
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        text_parts: list[str] = []

        for page_num, page in enumerate(reader.pages):
            try:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text.strip())
            except Exception:
                logger.debug(f"Failed to extract text from page {page_num + 1}")

        if not text_parts:
            logger.debug("PDF parsed but no text extracted (scanned/image PDF?)")
            return ""

        full_text = "\n\n".join(text_parts)

        # Truncate to max chars
        if len(full_text) > MAX_TEXT_CHARS:
            logger.info(
                f"PDF text truncated from {len(full_text)} to {MAX_TEXT_CHARS} chars"
            )
            full_text = full_text[:MAX_TEXT_CHARS]

        return full_text

    except PdfReadError as e:
        logger.warning(f"Invalid or corrupted PDF: {e}")
        return ""
    except Exception as e:
        logger.warning(f"PDF text extraction failed: {type(e).__name__}: {e}")
        return ""


async def _download_and_extract(
    client: httpx.AsyncClient,
    report: TrendReport,
    semaphore: asyncio.Semaphore,
) -> TrendReport:
    """Download a report's PDF and extract its text.

    Args:
        client: Shared httpx async client.
        report: The TrendReport to process.
        semaphore: Concurrency limiter.

    Returns:
        The same TrendReport with pdf_text populated (or unchanged on failure).
    """
    if not report.download_url:
        return report

    # Skip if already has text
    if report.pdf_text:
        logger.debug(f"PDF text already extracted for: {report.report_title[:60]}")
        return report

    async with semaphore:
        logger.info(f"Downloading PDF: {report.download_url[:80]}...")
        pdf_bytes = await _download_pdf(client, report.download_url)

        if pdf_bytes is None:
            return report

        logger.info(
            f"Extracting text from PDF ({len(pdf_bytes)} bytes): "
            f"{report.report_title[:60]}"
        )
        text = _extract_text(pdf_bytes)

        if text:
            report.pdf_text = text
            logger.info(
                f"PDF text extracted: {len(text)} chars for "
                f"{report.report_title[:60]}"
            )
        else:
            logger.warning(
                f"PDF text extraction returned empty: {report.report_title[:60]}"
            )

    return report


async def download_pdf_texts(
    reports: list[TrendReport],
    download_pdfs: bool = True,
) -> list[TrendReport]:
    """Download PDFs and extract text for all reports.

    Entry point for the pipeline. When download_pdfs is False, returns
    reports unchanged (pass-through mode).

    Args:
        reports: List of TrendReport items to process.
        download_pdfs: Whether to download and extract PDFs.

    Returns:
        The same list of TrendReport items with pdf_text populated
        where PDFs were successfully downloaded and parsed.
    """
    if not download_pdfs:
        logger.info("PDF download: disabled (downloadPdfs=False), pass-through")
        return reports

    # Filter to reports that have download_url and no existing pdf_text
    to_download = [
        r for r in reports
        if r.download_url and not r.pdf_text
    ]

    if not to_download:
        logger.info(
            f"PDF download: no reports with download URLs to process "
            f"({len(reports)} total)"
        )
        return reports

    logger.info(
        f"PDF download: processing {len(to_download)}/{len(reports)} reports "
        f"({MAX_CONCURRENT_DOWNLOADS} concurrent downloads)"
    )

    # Use shared httpx client with sensible defaults
    async with httpx.AsyncClient(
        timeout=PDF_DOWNLOAD_TIMEOUT,
        headers={
            "User-Agent": (
                "TrendReportBot/1.0 (research tool; "
                "+https://apify.com/tinamex/trend-report-stay-ahead)"
            ),
        },
        follow_redirects=True,
    ) as client:
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)

        tasks = [
            _download_and_extract(client, r, semaphore)
            for r in to_download
        ]
        await asyncio.gather(*tasks, return_exceptions=True)

    # Count results
    extracted_count = sum(
        1 for r in to_download if r.pdf_text
    )
    failed_count = len(to_download) - extracted_count
    total_chars = sum(len(r.pdf_text) for r in to_download)

    logger.info(
        f"PDF download complete: {extracted_count} extracted, "
        f"{failed_count} failed, {total_chars} total chars"
    )

    return reports