"""
Tests for the processing vs persistence API separation.

Covers:
  - process_document() backward compatibility (no document_id)
  - process_document(document_id="X") preserves X
  - make_failure(document_id="X") preserves X
  - process_and_store() generates exactly one document_id
  - same ID used for original storage and returned result
  - supplied document_id is reused for retry
  - stored_at is set after successful result persistence
  - failed processing result is persisted with success=False
  - get_document() does NOT rerun processing
  - saved result can be loaded back as a valid DocumentReadResult
  - serialization roundtrip (document_id, success, types, pages, elements,
    bboxes, confidence, errors, stored_at)

All Docling/OCR calls are mocked so these tests run without heavy dependencies.
Uses tmp_path for storage; never writes to the real development store.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from doc_read.pipeline.document_pipeline import (
    get_document,
    process_and_store,
    process_document,
)
from doc_read.schemas.document import (
    BoundingBox,
    DocumentElement,
    DocumentReadResult,
    DocumentType,
    ElementType,
    PageMetadata,
    ProcessingError,
    SourceProcessor,
)
from doc_read.storage.errors import DocumentNotFoundError
from doc_read.storage.local_store import LocalDocumentStore


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def store(tmp_path: Path) -> LocalDocumentStore:
    return LocalDocumentStore(root=tmp_path)


@pytest.fixture()
def pdf_file(tmp_path: Path) -> Path:
    """Minimal PDF-like file for testing (content not processed by real Docling)."""
    f = tmp_path / "report.pdf"
    f.write_bytes(b"%PDF-1.4 fake content")
    return f


def _make_mock_docling_doc(text: str = "Hello World") -> MagicMock:
    mock_doc = MagicMock()
    mock_doc.pages = {1: MagicMock(size=MagicMock(width=612.0, height=792.0))}
    item = MagicMock()
    item.text = text
    item.label = MagicMock(value="text")
    bbox = MagicMock(l=72, t=720, r=300, b=700)
    item.prov = [MagicMock(page_no=1, bbox=bbox)]
    mock_doc.texts = [item]
    mock_doc.tables = []
    mock_doc.pictures = []
    mock_doc.key_value_items = []
    return mock_doc


def _make_mock_conversion_result(mock_doc: MagicMock) -> MagicMock:
    result = MagicMock()
    result.document = mock_doc
    # Simulate ConversionStatus.SUCCESS without importing docling
    status = MagicMock()
    status.name = "SUCCESS"
    result.status = status
    return result


# ---------------------------------------------------------------------------
# process_document() — document_id parameter
# ---------------------------------------------------------------------------


class TestProcessDocumentDocumentId:
    def test_no_id_generates_uuid(self, pdf_file: Path) -> None:
        """Existing callers without document_id continue to work unchanged."""
        result = process_document(pdf_file)
        assert result.document_id  # truthy
        # Should be a valid UUID-like string (not empty)
        assert len(result.document_id) > 0

    def test_no_id_generates_unique_uuids(self, pdf_file: Path) -> None:
        """Each call without an ID produces a different document_id."""
        r1 = process_document(pdf_file)
        r2 = process_document(pdf_file)
        assert r1.document_id != r2.document_id

    def test_supplied_id_is_preserved_on_success(self, pdf_file: Path) -> None:
        """If document_id is provided, the result carries exactly that ID."""
        fixed_id = str(uuid.uuid4())
        with patch(
            "doc_read.parsing.docling_parser.DoclingParser._build_converter"
        ) as mock_build:
            from doc_read.ocr.ocr_config import OcrConfig

            mock_doc = _make_mock_docling_doc("text")
            mock_conv = MagicMock()
            mock_conv.convert.return_value = _make_mock_conversion_result(mock_doc)
            mock_build.return_value = mock_conv

            config = OcrConfig(scanned_threshold=10)
            result = process_document(pdf_file, ocr_config=config, document_id=fixed_id)

        assert result.document_id == fixed_id

    def test_supplied_id_is_preserved_on_failure(self, tmp_path: Path) -> None:
        """Even when processing fails, the supplied document_id is used."""
        fixed_id = str(uuid.uuid4())
        nonexistent = tmp_path / "ghost.pdf"
        result = process_document(nonexistent, document_id=fixed_id)
        assert result.document_id == fixed_id
        assert result.success is False

    def test_supplied_id_preserved_on_unsupported_type(self, tmp_path: Path) -> None:
        fixed_id = str(uuid.uuid4())
        bad_file = tmp_path / "file.xyz"
        bad_file.write_text("dummy")
        result = process_document(bad_file, document_id=fixed_id)
        assert result.document_id == fixed_id
        assert result.success is False


# ---------------------------------------------------------------------------
# make_failure() — document_id parameter
# ---------------------------------------------------------------------------


class TestMakeFailureDocumentId:
    def test_without_id_generates_uuid(self) -> None:
        r = DocumentReadResult.make_failure(
            filename="test.pdf",
            document_type=DocumentType.PDF,
            error_type="test_error",
            message="error",
        )
        assert r.document_id  # auto-generated

    def test_with_id_preserves_it(self) -> None:
        fixed_id = "my-stable-id-123"
        r = DocumentReadResult.make_failure(
            filename="test.pdf",
            document_type=DocumentType.PDF,
            error_type="test_error",
            message="error",
            document_id=fixed_id,
        )
        assert r.document_id == fixed_id

    def test_success_is_false(self) -> None:
        r = DocumentReadResult.make_failure(
            filename="test.pdf",
            document_type=DocumentType.UNSUPPORTED,
            error_type="unsupported_file_type",
            message="not supported",
        )
        assert r.success is False


# ---------------------------------------------------------------------------
# process_and_store() — single identity guarantee
# ---------------------------------------------------------------------------


class TestProcessAndStore:
    def _mock_process_document(self, fixed_id: str, pdf_file: Path) -> DocumentReadResult:
        """Return a mocked successful result carrying fixed_id."""
        return DocumentReadResult(
            document_id=fixed_id,
            filename=pdf_file.name,
            document_type=DocumentType.PDF,
            source_processor=SourceProcessor.DOCLING,
            task="read",
            success=True,
        )

    def test_generates_one_document_id(
        self, store: LocalDocumentStore, pdf_file: Path
    ) -> None:
        """process_and_store() must never create two IDs for one operation."""
        with patch(
            "doc_read.pipeline.document_pipeline.process_document"
        ) as mock_proc:
            captured_call_id: list[str] = []

            def fake_process(file_path, task="read", ocr_config=None, document_id=None):
                captured_call_id.append(document_id)
                return DocumentReadResult(
                    document_id=document_id,
                    filename=Path(file_path).name,
                    document_type=DocumentType.PDF,
                    source_processor=SourceProcessor.DOCLING,
                    task=task,
                    success=True,
                )

            mock_proc.side_effect = fake_process
            result = process_and_store(pdf_file, store)

        # Exactly one ID was generated
        assert len(captured_call_id) == 1
        generated_id = captured_call_id[0]
        assert generated_id is not None
        # The returned result carries the same ID
        assert result.document_id == generated_id

    def test_original_and_result_share_same_id(
        self, store: LocalDocumentStore, pdf_file: Path
    ) -> None:
        """The original file save and the returned result must use the same ID."""
        with patch(
            "doc_read.pipeline.document_pipeline.process_document"
        ) as mock_proc:
            def fake_process(file_path, task="read", ocr_config=None, document_id=None):
                return DocumentReadResult(
                    document_id=document_id,
                    filename=Path(file_path).name,
                    document_type=DocumentType.PDF,
                    source_processor=SourceProcessor.DOCLING,
                    task=task,
                    success=True,
                )
            mock_proc.side_effect = fake_process
            result = process_and_store(pdf_file, store)

        # original/ should exist under the same document_id
        original_dir = store._original_dir(result.document_id)
        assert original_dir.exists()
        assert any(original_dir.iterdir())

    def test_supplied_id_is_reused_for_retry(
        self, store: LocalDocumentStore, pdf_file: Path
    ) -> None:
        """Supplying an existing ID must reuse it, not create a new one."""
        existing_id = str(uuid.uuid4())

        with patch(
            "doc_read.pipeline.document_pipeline.process_document"
        ) as mock_proc:
            def fake_process(file_path, task="read", ocr_config=None, document_id=None):
                return DocumentReadResult(
                    document_id=document_id,
                    filename=Path(file_path).name,
                    document_type=DocumentType.PDF,
                    source_processor=SourceProcessor.DOCLING,
                    task=task,
                    success=True,
                )
            mock_proc.side_effect = fake_process
            result = process_and_store(pdf_file, store, document_id=existing_id)

        assert result.document_id == existing_id

    def test_stored_at_is_set_after_persistence(
        self, store: LocalDocumentStore, pdf_file: Path
    ) -> None:
        """stored_at must be populated after process_and_store()."""
        with patch(
            "doc_read.pipeline.document_pipeline.process_document"
        ) as mock_proc:
            def fake_process(file_path, task="read", ocr_config=None, document_id=None):
                return DocumentReadResult(
                    document_id=document_id,
                    filename=Path(file_path).name,
                    document_type=DocumentType.PDF,
                    source_processor=SourceProcessor.DOCLING,
                    task=task,
                    success=True,
                )
            mock_proc.side_effect = fake_process
            result = process_and_store(pdf_file, store)

        assert result.stored_at is not None
        assert result.stored_at.tzinfo is not None  # timezone-aware UTC

    def test_failed_result_is_persisted(
        self, store: LocalDocumentStore, pdf_file: Path
    ) -> None:
        """A processing failure must still be saved to the store."""
        with patch(
            "doc_read.pipeline.document_pipeline.process_document"
        ) as mock_proc:
            def fake_process(file_path, task="read", ocr_config=None, document_id=None):
                return DocumentReadResult(
                    document_id=document_id,
                    filename=Path(file_path).name,
                    document_type=DocumentType.PDF,
                    source_processor=SourceProcessor.DOCLING,
                    task=task,
                    success=False,
                    errors=[
                        ProcessingError(
                            error_type="parse_error",
                            message="docling failed",
                            recoverable=False,
                        )
                    ],
                )
            mock_proc.side_effect = fake_process
            result = process_and_store(pdf_file, store)

        assert result.success is False
        # The failure result must be loadable from the store
        loaded = store.load_result(result.document_id)
        assert loaded.success is False
        assert loaded.errors[0].error_type == "parse_error"

    def test_missing_file_raises_before_storage(
        self, store: LocalDocumentStore, tmp_path: Path
    ) -> None:
        """process_and_store() must raise FileNotFoundError before touching the store."""
        missing = tmp_path / "ghost.pdf"
        with pytest.raises(FileNotFoundError):
            process_and_store(missing, store)
        # Store should be completely empty
        root_children = list(store._root.iterdir()) if store._root.exists() else []
        assert root_children == []


# ---------------------------------------------------------------------------
# get_document() — retrieval without reprocessing
# ---------------------------------------------------------------------------


class TestGetDocument:
    def test_loads_stored_result(
        self, store: LocalDocumentStore
    ) -> None:
        """get_document() must return a valid DocumentReadResult without running OCR/Docling."""
        doc_id = str(uuid.uuid4())
        original = DocumentReadResult(
            document_id=doc_id,
            filename="stored.pdf",
            document_type=DocumentType.PDF,
            source_processor=SourceProcessor.DOCLING,
            task="read",
            success=True,
        )
        store.save_result(original)

        with patch("doc_read.pipeline.document_pipeline.process_document") as mock_proc:
            loaded = get_document(doc_id, store)
            mock_proc.assert_not_called()  # OCR/Docling must NOT run

        assert loaded.document_id == doc_id
        assert loaded.filename == "stored.pdf"

    def test_missing_document_raises_not_found(
        self, store: LocalDocumentStore
    ) -> None:
        missing_id = str(uuid.uuid4())
        with pytest.raises(DocumentNotFoundError, match=missing_id):
            get_document(missing_id, store)

    def test_retrieval_preserves_all_fields(
        self, store: LocalDocumentStore
    ) -> None:
        """All serialized fields survive a store → load roundtrip via get_document()."""
        doc_id = str(uuid.uuid4())
        el = DocumentElement(
            page_number=1,
            element_type=ElementType.TITLE,
            content="Chapter One",
            bbox=BoundingBox(x0=0.1, y0=0.05, x1=0.9, y1=0.15),
            confidence=0.98,
            source_processor=SourceProcessor.PADDLEOCR,
        )
        page = PageMetadata(
            page_number=1, width_pt=595.0, height_pt=842.0,
            element_count=1, ocr_applied=True
        )
        err = ProcessingError(
            error_type="minor_ocr", message="low contrast", recoverable=True
        )
        original = DocumentReadResult(
            document_id=doc_id,
            filename="full.pdf",
            document_type=DocumentType.PDF,
            source_processor=SourceProcessor.PADDLEOCR,
            task="summarise",
            success=True,
            pages=[page],
            elements=[el],
            errors=[err],
        )
        store.save_result(original)
        loaded = get_document(doc_id, store)

        # Core identity and status
        assert loaded.document_id == doc_id
        assert loaded.success is True
        assert loaded.document_type == DocumentType.PDF
        # Pages
        assert loaded.page_count == 1
        assert loaded.pages[0].ocr_applied is True
        # Elements
        assert loaded.total_elements == 1
        assert loaded.elements[0].content == "Chapter One"
        assert loaded.elements[0].element_type == ElementType.TITLE
        assert abs(loaded.elements[0].confidence - 0.98) < 1e-6
        assert loaded.elements[0].bbox is not None
        assert abs(loaded.elements[0].bbox.x0 - 0.1) < 1e-6
        # Errors
        assert loaded.has_errors is True
        assert loaded.errors[0].recoverable is True
        # stored_at was stamped during save_result
        assert loaded.stored_at is not None
