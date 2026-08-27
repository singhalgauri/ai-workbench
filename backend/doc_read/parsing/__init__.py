"""Parsing sub-package: file type detection and Docling document conversion."""

from .file_detector import detect_document_type, UnsupportedFileTypeError
from .docling_parser import DoclingParser, DoclingParseError

__all__ = [
    "detect_document_type",
    "UnsupportedFileTypeError",
    "DoclingParser",
    "DoclingParseError",
]
