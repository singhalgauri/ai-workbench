"""
Top-level document processing pipeline.

This is the primary public API for the doc_read module.  The orchestrator
(Member 2) calls process_document() and receives a DocumentReadResult.

Pipeline flow:

  NATIVE_DOCLING:
    file → DoclingParser (no OCR) → docling_normalizer → DocumentReadResult

  DOCLING_WITH_OCR:
    file → DoclingParser (RapidOCR enabled) → docling_normalizer → DocumentReadResult

  STANDALONE_OCR:
    file → rasterizer (page-by-page) → PaddleOcrWrapper → paddle_normalizer → DocumentReadResult

Error handling:
  - Structured errors are collected into DocumentReadResult.errors.
  - Page-level failures do not abort the whole document.
  - A document-level failure sets DocumentReadResult.success = False.

No tool-specific types (DoclingDocument, RawOcrLine) leak outside this module.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from doc_read.normalization.docling_normalizer import normalize_docling_result
from doc_read.normalization.paddle_normalizer import normalize_paddle_results
from doc_read.ocr.ocr_config import OcrConfig
from doc_read.ocr.paddle_ocr import OcrProcessingError, PaddleOcrWrapper
from doc_read.ocr.rasterizer import (
    RasterizationError,
    get_pdf_page_count,
    rasterize_pdf_page,
)
from doc_read.parsing.docling_parser import DoclingParseError, DoclingParser
from doc_read.parsing.file_detector import UnsupportedFileTypeError
from doc_read.pipeline.router import DocumentRouter, ProcessingStrategy
from doc_read.schemas.document import (
    DocumentElement,
    DocumentReadResult,
    DocumentType,
    PageMetadata,
    ProcessingError,
    SourceProcessor,
)
from doc_read.storage.errors import DocumentNotFoundError, StorageWriteError
from doc_read.storage.interface import DocumentStore

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def process_document(
    file_path: str | Path,
    task: str = "read",
    ocr_config: OcrConfig | None = None,
    document_id: str | None = None,
) -> DocumentReadResult:
    """
    Process a document and return a normalised DocumentReadResult.

    This is the single entry point intended to be called by the orchestrator.

    Args:
        file_path:   Path to the document file to process.
        task:        Arbitrary task label passed through to the result
                     (e.g. 'read', 'summarise').  Not used internally.
        ocr_config:  Controls OCR backend and heuristic parameters.
                     Defaults to OcrConfig() (RapidOCR, English, CPU).
        document_id: Stable logical identity for this document.  When omitted
                     a new UUID is generated (current behaviour).  Supply an
                     existing ID for retry/reprocessing so all artefacts share
                     the same identity.

    Returns:
        DocumentReadResult — always returned, even on failure.
        Check .success and .errors for failure information.
    """
    path = Path(file_path)
    config = ocr_config or OcrConfig()
    filename = path.name

    # Resolve document identity once; all downstream helpers use the same value.
    resolved_id: str = document_id if document_id is not None else str(uuid.uuid4())

    logger.info("process_document: starting '%s' (task=%s)", filename, task)

    # ------------------------------------------------------------------
    # Step 1: route
    # ------------------------------------------------------------------
    router = DocumentRouter(ocr_config=config)
    try:
        strategy, doc_type = router.route(path)
    except FileNotFoundError as exc:
        return DocumentReadResult.make_failure(
            filename=filename,
            document_type=DocumentType.UNSUPPORTED,
            error_type="file_not_found",
            message=str(exc),
            task=task,
            document_id=resolved_id,
        )
    except UnsupportedFileTypeError as exc:
        return DocumentReadResult.make_failure(
            filename=filename,
            document_type=DocumentType.UNSUPPORTED,
            error_type="unsupported_file_type",
            message=str(exc),
            task=task,
            document_id=resolved_id,
        )
    except Exception as exc:
        return DocumentReadResult.make_failure(
            filename=filename,
            document_type=DocumentType.UNSUPPORTED,
            error_type="routing_error",
            message=f"Unexpected error during routing: {exc}",
            task=task,
            document_id=resolved_id,
        )

    logger.info(
        "process_document: '%s' → strategy=%s, type=%s",
        filename,
        strategy.value,
        doc_type.value,
    )

    # ------------------------------------------------------------------
    # Step 2: dispatch to the appropriate processing path
    # ------------------------------------------------------------------
    if strategy == ProcessingStrategy.STANDALONE_OCR:
        return _run_standalone_ocr(path, doc_type, config, task, resolved_id)
    else:
        enable_ocr = strategy == ProcessingStrategy.DOCLING_WITH_OCR
        return _run_docling(path, doc_type, enable_ocr, config, task, resolved_id)


# ---------------------------------------------------------------------------
# Processing paths
# ---------------------------------------------------------------------------


def _run_docling(
    path: Path,
    doc_type: DocumentType,
    enable_ocr: bool,
    config: OcrConfig,
    task: str,
    document_id: str,
) -> DocumentReadResult:
    """Run Docling (with or without OCR) and normalise the result."""
    filename = path.name
    parser = DoclingParser(
        enable_ocr=enable_ocr,
        ocr_lang=config.lang,
        use_gpu=config.use_gpu,
    )
    processor = SourceProcessor.RAPIDOCR if enable_ocr else SourceProcessor.DOCLING

    try:
        docling_doc, page_sizes = parser.parse_with_page_sizes(path)
    except DoclingParseError as exc:
        return DocumentReadResult.make_failure(
            filename=filename,
            document_type=doc_type,
            error_type="docling_parse_error",
            message=str(exc),
            task=task,
            document_id=document_id,
        )
    except Exception as exc:
        return DocumentReadResult.make_failure(
            filename=filename,
            document_type=doc_type,
            error_type="unexpected_parse_error",
            message=f"Unexpected error during Docling parsing: {exc}",
            task=task,
            document_id=document_id,
        )

    # Normalise
    errors: list[ProcessingError] = []
    elements: list[DocumentElement] = []
    pages: list[PageMetadata] = []

    try:
        elements, pages = normalize_docling_result(
            docling_doc, page_sizes, ocr_applied=enable_ocr
        )
    except Exception as exc:
        logger.exception("Normalisation failed for '%s'", filename)
        errors.append(
            ProcessingError(
                error_type="normalisation_error",
                message=f"Failed to normalise Docling output: {exc}",
                recoverable=False,
            )
        )

    if not elements and not errors:
        errors.append(
            ProcessingError(
                error_type="empty_document",
                message="No content elements were extracted from the document.",
                recoverable=True,
            )
        )

    return DocumentReadResult(
        document_id=document_id,
        filename=filename,
        document_type=doc_type,
        pages=pages,
        elements=elements,
        errors=errors,
        success=not any(not e.recoverable for e in errors),
        source_processor=processor,
        task=task,
    )


def _run_standalone_ocr(
    path: Path,
    doc_type: DocumentType,
    config: OcrConfig,
    task: str,
    document_id: str,
) -> DocumentReadResult:
    """
    Rasterize each page of a PDF (or load an image) and run PaddleOCR.

    For image files, the image is loaded directly into PaddleOCR.
    For PDFs, each page is rasterized individually using PyMuPDF.
    """
    filename = path.name
    errors: list[ProcessingError] = []
    all_elements: list[DocumentElement] = []
    all_pages: list[PageMetadata] = []

    ocr_wrapper = PaddleOcrWrapper(
        lang=config.lang,
        use_gpu=config.use_gpu,
    )

    if doc_type == DocumentType.IMAGE:
        # Single-image case
        all_elements, all_pages, errors = _ocr_image_file(path, ocr_wrapper)
    else:
        # PDF: process page by page
        try:
            page_count = get_pdf_page_count(path)
        except RasterizationError as exc:
            return DocumentReadResult.make_failure(
                filename=filename,
                document_type=doc_type,
                error_type="rasterization_error",
                message=str(exc),
                task=task,
                document_id=document_id,
            )

        if page_count == 0:
            return DocumentReadResult(
                document_id=document_id,
                filename=filename,
                document_type=doc_type,
                source_processor=SourceProcessor.PADDLEOCR,
                task=task,
                errors=[
                    ProcessingError(
                        error_type="empty_document",
                        message="PDF has no pages.",
                        recoverable=True,
                    )
                ],
            )

        for page_idx in range(page_count):
            page_elements, page_meta, page_errors = _ocr_pdf_page(
                path, page_idx, ocr_wrapper, config.raster_dpi
            )
            all_elements.extend(page_elements)
            all_pages.append(page_meta)
            errors.extend(page_errors)

    return DocumentReadResult(
        document_id=document_id,
        filename=filename,
        document_type=doc_type,
        pages=all_pages,
        elements=all_elements,
        errors=errors,
        success=not any(not e.recoverable for e in errors),
        source_processor=SourceProcessor.PADDLEOCR,
        task=task,
    )


def _ocr_pdf_page(
    path: Path,
    page_idx: int,
    ocr_wrapper: PaddleOcrWrapper,
    dpi: int,
) -> tuple[list[DocumentElement], PageMetadata, list[ProcessingError]]:
    """Rasterize one PDF page and run OCR. Returns elements, page meta, errors."""
    page_no = page_idx + 1  # 1-based
    errors: list[ProcessingError] = []

    try:
        image = rasterize_pdf_page(path, page_idx, dpi=dpi)
    except RasterizationError as exc:
        logger.warning("Rasterization failed for page %d: %s", page_no, exc)
        errors.append(
            ProcessingError(
                error_type="rasterization_error",
                message=str(exc),
                page_number=page_no,
                recoverable=True,
            )
        )
        # Return a stub page with no elements (dimensions unknown after failure)
        page_meta = PageMetadata(
            page_number=page_no,
            width_pt=1.0,   # sentinel: real dimensions unavailable
            height_pt=1.0,
            element_count=0,
            ocr_applied=False,
        )
        return [], page_meta, errors

    img_w, img_h = float(image.width), float(image.height)

    try:
        raw_lines = ocr_wrapper.run_ocr(image)
    except OcrProcessingError as exc:
        logger.warning("OCR failed for page %d: %s", page_no, exc)
        errors.append(
            ProcessingError(
                error_type="ocr_error",
                message=str(exc),
                page_number=page_no,
                recoverable=True,
            )
        )
        page_meta = PageMetadata(
            page_number=page_no,
            width_pt=img_w,
            height_pt=img_h,
            element_count=0,
            ocr_applied=False,
        )
        return [], page_meta, errors

    elements, page_meta = normalize_paddle_results(raw_lines, img_w, img_h, page_no)
    return elements, page_meta, errors


def _ocr_image_file(
    path: Path,
    ocr_wrapper: PaddleOcrWrapper,
) -> tuple[list[DocumentElement], list[PageMetadata], list[ProcessingError]]:
    """Load an image file and run OCR directly."""
    errors: list[ProcessingError] = []

    try:
        from PIL import Image

        image = Image.open(path).convert("RGB")
    except Exception as exc:
        err = ProcessingError(
            error_type="image_load_error",
            message=f"Cannot open image '{path.name}': {exc}",
            page_number=1,
            recoverable=False,
        )
        stub_page = PageMetadata(
            page_number=1, width_pt=0.0, height_pt=0.0, element_count=0, ocr_applied=False
        )
        return [], [stub_page], [err]

    img_w, img_h = float(image.width), float(image.height)

    try:
        raw_lines = ocr_wrapper.run_ocr(image)
    except OcrProcessingError as exc:
        err = ProcessingError(
            error_type="ocr_error",
            message=str(exc),
            page_number=1,
            recoverable=True,
        )
        page_meta = PageMetadata(
            page_number=1,
            width_pt=img_w,
            height_pt=img_h,
            element_count=0,
            ocr_applied=False,
        )
        return [], [page_meta], [err]

    elements, page_meta = normalize_paddle_results(raw_lines, img_w, img_h, page_number=1)
    return elements, [page_meta], errors


# ---------------------------------------------------------------------------
# Persistence-aware API
# ---------------------------------------------------------------------------


def process_and_store(
    file_path: str | Path,
    store: DocumentStore,
    task: str = "read",
    ocr_config: OcrConfig | None = None,
    document_id: str | None = None,
) -> DocumentReadResult:
    """
    Process a document and persist both the original file and the result.

    This is the persistence-aware wrapper around :func:`process_document`.
    It guarantees that the original file, the processed result, and the
    returned :class:`~doc_read.schemas.document.DocumentReadResult` all share
    the **same** ``document_id``.

    Args:
        file_path:   Path to the document file to process.
        store:       A :class:`~doc_read.storage.interface.DocumentStore`
                     instance that handles persistence.
        task:        Task label forwarded to :func:`process_document`.
        ocr_config:  OCR configuration forwarded to :func:`process_document`.
        document_id: Stable document identity.  If omitted a new UUID is
                     generated.  Supply an existing ID to retry/reprocess
                     the same logical document without creating a new identity.

    Returns:
        The :class:`~doc_read.schemas.document.DocumentReadResult` — includes
        both processing output and persistence metadata (``stored_at``).

    Raises:
        :class:`~doc_read.storage.errors.StorageWriteError`: when any
        persistence operation fails.
    """
    path = Path(file_path)

    # ------------------------------------------------------------------
    # Step 1: Validate source file existence before doing any work.
    # ------------------------------------------------------------------
    if not path.exists():
        raise FileNotFoundError(f"Source file not found: {path}")

    # ------------------------------------------------------------------
    # Step 2: Resolve document identity — ONE UUID for everything.
    # ------------------------------------------------------------------
    resolved_id: str = document_id if document_id is not None else str(uuid.uuid4())

    logger.info(
        "process_and_store: starting '%s' (id=%s, task=%s)",
        path.name,
        resolved_id,
        task,
    )

    # ------------------------------------------------------------------
    # Step 3: Save the original file.
    # ------------------------------------------------------------------
    store.save_original(resolved_id, path)

    # ------------------------------------------------------------------
    # Step 4: Process the document using the SAME resolved_id.
    #         process_document() will NOT generate its own UUID.
    # ------------------------------------------------------------------
    result = process_document(
        file_path=path,
        task=task,
        ocr_config=ocr_config,
        document_id=resolved_id,
    )

    # ------------------------------------------------------------------
    # Step 5: Persist the result (success or failure).
    #         store.save_result() stamps result.stored_at before writing.
    # ------------------------------------------------------------------
    store.save_result(result)

    logger.info(
        "process_and_store: persisted '%s' (success=%s, stored_at=%s)",
        resolved_id,
        result.success,
        result.stored_at,
    )

    return result


def get_document(
    document_id: str,
    store: DocumentStore,
) -> DocumentReadResult:
    """
    Load a previously stored document result.

    This does NOT re-run Docling or OCR.  It deserializes and validates the
    JSON that was persisted by :func:`process_and_store`.

    Args:
        document_id: The stable document identity assigned at processing time.
        store:       The :class:`~doc_read.storage.interface.DocumentStore`
                     that holds the persisted result.

    Returns:
        The deserialized :class:`~doc_read.schemas.document.DocumentReadResult`.

    Raises:
        :class:`~doc_read.storage.errors.DocumentNotFoundError`: when no result
        exists for *document_id*.
        :class:`~doc_read.storage.errors.StorageDeserializationError`: when the
        stored JSON is malformed or fails Pydantic validation.
    """
    logger.debug("get_document: loading '%s'", document_id)
    return store.load_result(document_id)
