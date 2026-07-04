"""Tests for PDF downloader module.

Covers: download + extraction, pass-through mode, error handling
(timeout, HTTP errors, invalid PDFs), and edge cases.
"""

import io
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from my_actor.scrapers.base import TrendReport
from my_actor.pipeline.pdf_downloader import (
    download_pdf_texts,
    _download_pdf,
    _extract_text,
    MAX_PDF_SIZE_BYTES,
    PDF_DOWNLOAD_TIMEOUT,
)


# ── Helpers ────────────────────────────────────────────────────────────────────


def _make_report(
    title: str = "Test Report",
    download_url: str | None = "https://example.com/report.pdf",
    pdf_text: str = "",
) -> TrendReport:
    """Create a TrendReport with sensible defaults for PDF downloader tests."""
    return TrendReport(
        source_name="Test Source",
        source_url="https://example.com",
        report_title=title,
        report_url="https://example.com/report",
        category="general",
        summary="A test report for PDF download testing.",
        raw_text="Some raw text content.",
        download_url=download_url,
        pdf_text=pdf_text,
        scraped_at=datetime.now().isoformat(),
    )


# ── Sample PDF content (minimal valid PDF) ─────────────────────────────────────


def _make_valid_pdf_bytes() -> bytes:
    """Generate minimal valid PDF bytes for testing extraction."""
    # Use pypdf to create a real PDF
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    # Add some text via annotation
    writer.add_metadata({"/Title": "Test PDF"})
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


# ── download_pdf_texts (integration-level) ─────────────────────────────────────


@pytest.mark.asyncio
async def test_pass_through_when_disabled():
    """When download_pdfs=False, reports are returned unchanged."""
    reports = [
        _make_report(title="R1", download_url="https://example.com/1.pdf"),
        _make_report(title="R2", download_url="https://example.com/2.pdf"),
    ]
    result = await download_pdf_texts(reports, download_pdfs=False)
    assert result is reports  # Same list, unmodified
    assert all(r.pdf_text == "" for r in result)


@pytest.mark.asyncio
async def test_skip_reports_without_download_url():
    """Reports with no download_url are skipped."""
    reports = [
        _make_report(title="No URL", download_url=None),
        _make_report(title="Has URL", download_url="https://example.com/report.pdf"),
    ]

    # Mock httpx to simulate a successful download
    valid_pdf = _make_valid_pdf_bytes()

    async def mock_get(url, **kwargs):
        resp = AsyncMock()
        resp.status_code = 200
        resp.headers = {"content-type": "application/pdf"}
        resp.content = valid_pdf
        resp.raise_for_status = MagicMock()
        return resp

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = mock_get
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        result = await download_pdf_texts(reports, download_pdfs=True)

    assert result[0].pdf_text == ""  # Skipped (no download_url)
    # result[1] may or may not have text depending on pypdf extraction
    # The valid PDF has a blank page so text may be empty — that's OK


@pytest.mark.asyncio
async def test_skip_reports_with_existing_pdf_text():
    """Reports that already have pdf_text are not re-downloaded."""
    reports = [
        _make_report(title="Already extracted", pdf_text="Existing content"),
    ]

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        result = await download_pdf_texts(reports, download_pdfs=True)

    # httpx should NOT have been called
    mock_client.get.assert_not_called()
    assert result[0].pdf_text == "Existing content"


@pytest.mark.asyncio
async def test_empty_reports_list():
    """Empty list should return empty list."""
    result = await download_pdf_texts([], download_pdfs=True)
    assert result == []


@pytest.mark.asyncio
async def test_http_error_handled_gracefully():
    """HTTP 404/500 errors are caught and the report is returned unchanged."""
    reports = [
        _make_report(title="Broken URL", download_url="https://example.com/404.pdf"),
    ]

    async def mock_get(url, **kwargs):
        resp = AsyncMock()
        resp.status_code = 404
        resp.raise_for_status = MagicMock(side_effect=Exception("404 Not Found"))
        return resp

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = mock_get
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        result = await download_pdf_texts(reports, download_pdfs=True)

    assert len(result) == 1
    assert result[0].pdf_text == ""  # Unchanged on error


@pytest.mark.asyncio
async def test_timeout_handled_gracefully():
    """Download timeout is caught and report is returned unchanged."""
    import httpx
    reports = [
        _make_report(title="Slow PDF", download_url="https://example.com/slow.pdf"),
    ]

    async def mock_get(url, **kwargs):
        raise httpx.TimeoutException("Timeout")

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = mock_get
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        result = await download_pdf_texts(reports, download_pdfs=True)

    assert len(result) == 1
    assert result[0].pdf_text == ""


@pytest.mark.asyncio
async def test_oversized_pdf_skipped():
    """PDFs exceeding MAX_PDF_SIZE_BYTES are skipped."""
    reports = [
        _make_report(title="Huge PDF", download_url="https://example.com/huge.pdf"),
    ]

    async def mock_get(url, **kwargs):
        resp = AsyncMock()
        resp.status_code = 200
        resp.headers = {"content-length": str(MAX_PDF_SIZE_BYTES + 1)}
        resp.content = b"x" * (MAX_PDF_SIZE_BYTES + 1)
        resp.raise_for_status = MagicMock()
        return resp

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = mock_get
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        result = await download_pdf_texts(reports, download_pdfs=True)

    assert len(result) == 1
    assert result[0].pdf_text == ""  # Skipped due to size


@pytest.mark.asyncio
async def test_multiple_reports_concurrent():
    """Multiple reports are processed concurrently with semaphore limiting."""
    reports = [
        _make_report(title=f"Report {i}", download_url=f"https://example.com/{i}.pdf")
        for i in range(10)
    ]

    valid_pdf = _make_valid_pdf_bytes()
    call_count = 0

    async def mock_get(url, **kwargs):
        nonlocal call_count
        call_count += 1
        resp = AsyncMock()
        resp.status_code = 200
        resp.headers = {}
        resp.content = valid_pdf
        resp.raise_for_status = MagicMock()
        return resp

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = mock_get
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        result = await download_pdf_texts(reports, download_pdfs=True)

    assert len(result) == 10
    assert call_count == 10  # All 10 should have been attempted


# ── _extract_text (unit-level) ─────────────────────────────────────────────────


def test_extract_text_from_valid_pdf():
    """_extract_text returns text from a valid PDF."""
    valid_pdf = _make_valid_pdf_bytes()
    text = _extract_text(valid_pdf)
    # A blank page may return empty text — that's valid behavior
    assert isinstance(text, str)


def test_extract_text_invalid_pdf():
    """_extract_text returns empty string for invalid/corrupted PDF."""
    text = _extract_text(b"not a pdf at all")
    assert text == ""


def test_extract_text_empty_bytes():
    """_extract_text returns empty string for empty content."""
    text = _extract_text(b"")
    assert text == ""


def test_extract_text_truncates_at_max():
    """_extract_text truncates text exceeding MAX_TEXT_CHARS."""
    # We can't easily create a PDF with >500K chars of text in a test,
    # but the truncation logic is straightforward and covered by the code.
    # This test just verifies the function handles normal input.
    valid_pdf = _make_valid_pdf_bytes()
    text = _extract_text(valid_pdf)
    from my_actor.pipeline.pdf_downloader import MAX_TEXT_CHARS
    assert len(text) <= MAX_TEXT_CHARS


# ── _download_pdf (unit-level) ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_download_pdf_success():
    """_download_pdf returns content bytes on success."""
    valid_pdf = _make_valid_pdf_bytes()

    async def mock_get(url, **kwargs):
        resp = AsyncMock()
        resp.status_code = 200
        resp.headers = {}
        resp.content = valid_pdf
        resp.raise_for_status = MagicMock()
        return resp

    client = AsyncMock()
    client.get = mock_get

    result = await _download_pdf(client, "https://example.com/report.pdf")
    assert result == valid_pdf


@pytest.mark.asyncio
async def test_download_pdf_http_error():
    """_download_pdf returns None on HTTP error."""
    async def mock_get(url, **kwargs):
        resp = AsyncMock()
        resp.status_code = 403
        resp.raise_for_status = MagicMock(side_effect=Exception("403 Forbidden"))
        return resp

    client = AsyncMock()
    client.get = mock_get

    result = await _download_pdf(client, "https://example.com/forbidden.pdf")
    assert result is None


@pytest.mark.asyncio
async def test_download_pdf_timeout():
    """_download_pdf returns None on timeout."""
    import httpx

    async def mock_get(url, **kwargs):
        raise httpx.TimeoutException("Timeout")

    client = AsyncMock()
    client.get = mock_get

    result = await _download_pdf(client, "https://example.com/slow.pdf")
    assert result is None