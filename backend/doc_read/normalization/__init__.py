"""Normalization sub-package: converts tool outputs into the common schema."""

from .docling_normalizer import normalize_docling_result
from .paddle_normalizer import normalize_paddle_results

__all__ = [
    "normalize_docling_result",
    "normalize_paddle_results",
]
