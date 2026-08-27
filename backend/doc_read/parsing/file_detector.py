"""
File type detection for the doc_read module.

Strategy:
  1. Try python-magic (libmagic) for reliable MIME-type detection.
  2. Fall back to extension-based detection if python-magic is unavailable
     or returns an ambiguous result.

The detector is intentionally isolated so it can be improved independently
of the rest of the pipeline.
"""

from __future__ import annotations

import logging
from pathlib import Path

from doc_read.schemas.document import DocumentType

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class UnsupportedFileTypeError(ValueError):
    """Raised when a file's type cannot be mapped to a supported DocumentType."""

    def __init__(self, path: str | Path, mime: str | None = None) -> None:
        self.path = Path(path)
        self.mime = mime
        super().__init__(
            f"Unsupported file type for '{self.path.name}'"
            + (f" (MIME: {mime})" if mime else "")
        )


# ---------------------------------------------------------------------------
# MIME → DocumentType mapping
# ---------------------------------------------------------------------------

_MIME_MAP: dict[str, DocumentType] = {
    "application/pdf": DocumentType.PDF,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DocumentType.DOCX,
    "application/msword": DocumentType.DOCX,
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": DocumentType.PPTX,
    "application/vnd.ms-powerpoint": DocumentType.PPTX,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": DocumentType.XLSX,
    "application/vnd.ms-excel": DocumentType.XLSX,
    "text/html": DocumentType.HTML,
    "application/xhtml+xml": DocumentType.HTML,
    "text/markdown": DocumentType.MARKDOWN,
    "text/plain": DocumentType.TEXT,
    "image/png": DocumentType.IMAGE,
    "image/jpeg": DocumentType.IMAGE,
    "image/tiff": DocumentType.IMAGE,
    "image/bmp": DocumentType.IMAGE,
    "image/webp": DocumentType.IMAGE,
    "image/gif": DocumentType.IMAGE,
}

_EXTENSION_MAP: dict[str, DocumentType] = {
    ".pdf": DocumentType.PDF,
    ".docx": DocumentType.DOCX,
    ".doc": DocumentType.DOCX,
    ".pptx": DocumentType.PPTX,
    ".ppt": DocumentType.PPTX,
    ".xlsx": DocumentType.XLSX,
    ".xls": DocumentType.XLSX,
    ".html": DocumentType.HTML,
    ".htm": DocumentType.HTML,
    ".md": DocumentType.MARKDOWN,
    ".markdown": DocumentType.MARKDOWN,
    ".txt": DocumentType.TEXT,
    ".png": DocumentType.IMAGE,
    ".jpg": DocumentType.IMAGE,
    ".jpeg": DocumentType.IMAGE,
    ".tiff": DocumentType.IMAGE,
    ".tif": DocumentType.IMAGE,
    ".bmp": DocumentType.IMAGE,
    ".webp": DocumentType.IMAGE,
    ".gif": DocumentType.IMAGE,
}


# ---------------------------------------------------------------------------
# Detection logic
# ---------------------------------------------------------------------------


def _detect_via_magic(path: Path) -> DocumentType | None:
    """
    Attempt MIME-type detection using python-magic.

    Returns None if python-magic is not installed or detection fails,
    allowing the caller to fall back to extension detection.
    """
    try:
        import magic  # type: ignore[import]

        mime = magic.from_file(str(path), mime=True)
        logger.debug("python-magic detected MIME '%s' for '%s'", mime, path.name)

        # Normalise: strip optional parameters like '; charset=utf-8'
        mime_base = mime.split(";")[0].strip().lower()
        return _MIME_MAP.get(mime_base)
    except ImportError:
        logger.debug("python-magic not available; falling back to extension detection")
        return None
    except Exception as exc:  # noqa: BLE001
        logger.debug("python-magic failed for '%s': %s", path.name, exc)
        return None


def _detect_via_extension(path: Path) -> DocumentType | None:
    """Extension-based fallback detection."""
    suffix = path.suffix.lower()
    result = _EXTENSION_MAP.get(suffix)
    if result:
        logger.debug("Extension '%s' mapped to %s for '%s'", suffix, result, path.name)
    return result


def detect_document_type(file_path: str | Path) -> DocumentType:
    """
    Detect the document type of *file_path*.

    Detection order:
      1. python-magic (MIME-type from file bytes)
      2. File extension

    Raises:
        FileNotFoundError: if the file does not exist.
        UnsupportedFileTypeError: if the type cannot be determined.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if not path.is_file():
        raise ValueError(f"Path is not a regular file: {path}")

    doc_type = _detect_via_magic(path) or _detect_via_extension(path)

    if doc_type is None:
        raise UnsupportedFileTypeError(path)

    logger.info("Detected document type %s for '%s'", doc_type.value, path.name)
    return doc_type
