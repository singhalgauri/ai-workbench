"""
pytest configuration and shared fixtures for the doc_read test suite.

Fixtures generate minimal in-memory documents and tmp-dir files
so that unit tests don't require heavy model loading.
"""

from __future__ import annotations

import io
import struct
import zlib
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Minimal PDF builder (no external dependencies)
# ---------------------------------------------------------------------------

def _build_minimal_pdf(text: str = "Hello World") -> bytes:
    """
    Build a byte-correct single-page PDF with the given text.

    This is a hand-crafted PDF so that unit tests have a real, parseable
    PDF without requiring reportlab, fpdf, or any other library.
    The text is embedded as a PDF text stream.
    """
    # Encode text as a simple PDF text stream
    page_stream = (
        f"BT\n/F1 12 Tf\n72 720 Td\n({text}) Tj\nET"
    ).encode()

    objects = {}

    # Object 1: Catalog
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    # Object 2: Pages
    objects[2] = b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"
    # Object 3: Page
    objects[3] = (
        b"<< /Type /Page /Parent 2 0 R "
        b"/MediaBox [0 0 612 792] "
        b"/Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>"
    )
    # Object 4: Content stream
    stream_content = page_stream
    objects[4] = (
        b"<< /Length " + str(len(stream_content)).encode() + b" >>\n"
        b"stream\n" + stream_content + b"\nendstream"
    )
    # Object 5: Font
    objects[5] = (
        b"<< /Type /Font /Subtype /Type1 "
        b"/BaseFont /Helvetica >>"
    )

    # Build the PDF body
    body = b"%PDF-1.4\n"
    offsets: dict[int, int] = {}

    for obj_num in sorted(objects):
        offsets[obj_num] = len(body)
        body += f"{obj_num} 0 obj\n".encode()
        body += objects[obj_num]
        body += b"\nendobj\n"

    # Cross-reference table
    xref_offset = len(body)
    xref = f"xref\n0 {len(objects) + 1}\n"
    xref += "0000000000 65535 f \n"
    for obj_num in sorted(objects):
        xref += f"{offsets[obj_num]:010d} 00000 n \n"

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF"
    )

    return body + xref.encode() + trailer.encode()


def _build_empty_pdf() -> bytes:
    """Build a valid PDF with no text content (simulates scanned/blank page)."""
    return _build_minimal_pdf(text="")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def native_pdf_path(tmp_path: Path) -> Path:
    """Path to a minimal native-text PDF."""
    p = tmp_path / "native_sample.pdf"
    p.write_bytes(_build_minimal_pdf("Hello World. This is a test document."))
    return p


@pytest.fixture()
def empty_pdf_path(tmp_path: Path) -> Path:
    """Path to a valid PDF with no extractable text (simulates scanned page)."""
    p = tmp_path / "empty_sample.pdf"
    p.write_bytes(_build_empty_pdf())
    return p


@pytest.fixture()
def nonexistent_path(tmp_path: Path) -> Path:
    """A path that does not exist."""
    return tmp_path / "does_not_exist.pdf"


@pytest.fixture()
def corrupt_pdf_path(tmp_path: Path) -> Path:
    """A file with a .pdf extension but garbage content."""
    p = tmp_path / "corrupt.pdf"
    p.write_bytes(b"\x00\x01\x02garbage data that is not a valid PDF")
    return p


@pytest.fixture()
def text_file_path(tmp_path: Path) -> Path:
    """A plain text file."""
    p = tmp_path / "sample.txt"
    p.write_text("This is plain text content.", encoding="utf-8")
    return p


@pytest.fixture()
def unsupported_file_path(tmp_path: Path) -> Path:
    """A binary file with an unsupported extension."""
    p = tmp_path / "data.xyz"
    p.write_bytes(b"\xDE\xAD\xBE\xEF")
    return p


@pytest.fixture()
def sample_png_path(tmp_path: Path) -> Path:
    """A minimal valid PNG image (1x1 white pixel)."""
    # Minimal PNG: IHDR + IDAT + IEND
    def _make_chunk(chunk_type: bytes, data: bytes) -> bytes:
        length = struct.pack(">I", len(data))
        crc = struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
        return length + chunk_type + data + crc

    signature = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)  # 1x1 RGB
    ihdr = _make_chunk(b"IHDR", ihdr_data)
    raw_row = b"\x00\xFF\xFF\xFF"  # filter=0, RGB white
    idat = _make_chunk(b"IDAT", zlib.compress(raw_row))
    iend = _make_chunk(b"IEND", b"")

    p = tmp_path / "sample.png"
    p.write_bytes(signature + ihdr + idat + iend)
    return p
