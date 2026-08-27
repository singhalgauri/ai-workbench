"""
Core Pydantic schemas for the doc_read module.

These schemas define the common internal document representation that is
independent of Docling and PaddleOCR internals. All other modules normalise
their tool-specific outputs into these types before returning to callers.

Schema stability contract:
  - DocumentReadResult is the public surface consumed by the orchestrator.
  - DocumentElement / PageMetadata are consumed by the RAG module.
  - Internal tool representations must NOT leak beyond the normalization layer.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, model_validator


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class DocumentType(str, Enum):
    """Broad category of the source document."""

    PDF = "pdf"
    DOCX = "docx"
    PPTX = "pptx"
    XLSX = "xlsx"
    IMAGE = "image"
    HTML = "html"
    MARKDOWN = "markdown"
    TEXT = "text"
    UNSUPPORTED = "unsupported"


class ElementType(str, Enum):
    """Semantic type of an extracted document element."""

    TEXT = "text"
    TITLE = "title"
    LIST_ITEM = "list_item"
    TABLE = "table"
    CAPTION = "caption"
    IMAGE = "image"
    UNKNOWN = "unknown"


class SourceProcessor(str, Enum):
    """Which tool produced this element.

    Kept as an explicit enum so downstream consumers can filter or weight
    elements by extraction method without parsing free-form strings.
    """

    DOCLING = "docling"
    PADDLEOCR = "paddleocr"
    RAPIDOCR = "rapidocr"  # Docling's built-in RapidOCR path


# ---------------------------------------------------------------------------
# Geometric primitives
# ---------------------------------------------------------------------------


class BoundingBox(BaseModel):
    """
    Normalised bounding box in the range [0.0, 1.0] relative to page size.

    Coordinate origin: top-left corner of the page.
      x0, y0 — top-left of the bounding box
      x1, y1 — bottom-right of the bounding box

    All normalisation from tool-specific coordinate systems (Docling uses
    bottom-left origin; PaddleOCR uses 4-point polygons in pixel space) is
    performed in the normalization layer before constructing this object.
    """

    x0: float = Field(ge=0.0, le=1.0, description="Normalised left edge [0, 1]")
    y0: float = Field(ge=0.0, le=1.0, description="Normalised top edge [0, 1]")
    x1: float = Field(ge=0.0, le=1.0, description="Normalised right edge [0, 1]")
    y1: float = Field(ge=0.0, le=1.0, description="Normalised bottom edge [0, 1]")

    @model_validator(mode="after")
    def _check_ordering(self) -> "BoundingBox":
        if self.x0 > self.x1:
            raise ValueError(f"x0 ({self.x0}) must be <= x1 ({self.x1})")
        if self.y0 > self.y1:
            raise ValueError(f"y0 ({self.y0}) must be <= y1 ({self.y1})")
        return self

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def area(self) -> float:
        return self.width * self.height


# ---------------------------------------------------------------------------
# Page-level metadata
# ---------------------------------------------------------------------------


class PageMetadata(BaseModel):
    """Physical and logical metadata for a single document page."""

    page_number: int = Field(ge=1, description="1-based page number")
    width_pt: float = Field(gt=0.0, description="Page width in points (or pixels for images)")
    height_pt: float = Field(gt=0.0, description="Page height in points (or pixels for images)")
    element_count: int = Field(ge=0, default=0, description="Number of elements extracted from this page")
    ocr_applied: bool = Field(default=False, description="True if OCR was run on this page")


# ---------------------------------------------------------------------------
# Document elements
# ---------------------------------------------------------------------------


class DocumentElement(BaseModel):
    """
    A single extracted content element from a document.

    This is the atomic unit consumed by the RAG module. Each element
    carries its text content, position, page context, and provenance.
    """

    element_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Stable unique identifier for this element",
    )
    page_number: int = Field(ge=1, description="1-based page number this element appears on")
    element_type: ElementType = Field(default=ElementType.UNKNOWN)
    content: str = Field(description="Extracted text or alt-text for non-text elements")
    bbox: Optional[BoundingBox] = Field(
        default=None,
        description="Normalised bounding box; None if position is unavailable",
    )
    confidence: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="OCR confidence score [0, 1]; None for native/structured extraction",
    )
    source_processor: SourceProcessor = Field(
        description="Tool that produced this element"
    )


# ---------------------------------------------------------------------------
# Error container
# ---------------------------------------------------------------------------


class ProcessingError(BaseModel):
    """
    Structured error record. Errors are collected rather than raised so
    that partial results are still returned to the caller.
    """

    error_type: str = Field(description="Short machine-readable error category")
    message: str = Field(description="Human-readable description")
    page_number: Optional[int] = Field(
        default=None,
        description="Page where the error occurred, if applicable",
    )
    recoverable: bool = Field(
        default=True,
        description="If False, the entire document failed; if True, only this page/element",
    )


# ---------------------------------------------------------------------------
# Top-level result
# ---------------------------------------------------------------------------


class DocumentReadResult(BaseModel):
    """
    Top-level result returned by process_document() to the orchestrator.

    Design notes:
      - `elements` is a flat list; RAG can group by page_number as needed.
      - `errors` is populated instead of raising exceptions for partial failures.
      - `success` is False only when the document could not be processed at all.
        Partial page failures still yield success=True with errors recorded.
    """

    document_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Unique identifier for this processing run",
    )
    filename: str = Field(description="Original filename (basename only, no path)")
    document_type: DocumentType
    pages: list[PageMetadata] = Field(default_factory=list)
    elements: list[DocumentElement] = Field(default_factory=list)
    errors: list[ProcessingError] = Field(default_factory=list)
    success: bool = Field(
        default=True,
        description="False only if the document could not be processed at all",
    )
    source_processor: SourceProcessor = Field(
        description="Primary processor used for this document"
    )
    task: str = Field(default="read", description="Task label passed by the caller")
    stored_at: Optional[datetime] = Field(
        default=None,
        description="UTC timestamp of when the result was persisted; None if not stored",
    )

    @property
    def total_elements(self) -> int:
        return len(self.elements)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0

    @classmethod
    def make_failure(
        cls,
        filename: str,
        document_type: DocumentType,
        error_type: str,
        message: str,
        task: str = "read",
        document_id: Optional[str] = None,
    ) -> "DocumentReadResult":
        """Factory for a completely-failed document result.

        Args:
            document_id: If supplied, the returned result uses this ID rather than
                         generating a new one.  Pass the caller-resolved ID here so
                         that failure results share the same identity as the
                         corresponding original-file save.
        """
        kwargs: dict = dict(
            filename=Path(filename).name,
            document_type=document_type,
            success=False,
            source_processor=SourceProcessor.DOCLING,
            task=task,
            errors=[
                ProcessingError(
                    error_type=error_type,
                    message=message,
                    recoverable=False,
                )
            ],
        )
        if document_id is not None:
            kwargs["document_id"] = document_id
        return cls(**kwargs)
