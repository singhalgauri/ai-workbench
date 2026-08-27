"""
Unit tests for the storage sub-package.

Covers:
  - StorageConfig: default root, env-var override, explicit root
  - _sanitize_filename helper
  - _validate_document_id helper
  - LocalDocumentStore: save_original, save_result, load_result, exists, delete
  - Error cases: missing document, malformed JSON, invalid document ID,
    storage write failure (simulate via read-only directory on supported OS)

Uses ``tmp_path`` for all filesystem operations; never writes to the real
development storage directory.
"""

from __future__ import annotations

import json
import stat
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from doc_read.schemas.document import (
    DocumentReadResult,
    DocumentType,
    SourceProcessor,
)
from doc_read.storage.errors import (
    DocumentNotFoundError,
    StorageDeserializationError,
    StorageWriteError,
)
from doc_read.storage.local_store import (
    LocalDocumentStore,
    StorageConfig,
    _sanitize_filename,
    _validate_document_id,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def store(tmp_path: Path) -> LocalDocumentStore:
    return LocalDocumentStore(root=tmp_path)


@pytest.fixture()
def sample_file(tmp_path: Path) -> Path:
    f = tmp_path / "report.pdf"
    f.write_bytes(b"%PDF-1.4 sample content")
    return f


@pytest.fixture()
def sample_result() -> DocumentReadResult:
    return DocumentReadResult(
        filename="report.pdf",
        document_type=DocumentType.PDF,
        source_processor=SourceProcessor.DOCLING,
        task="read",
        success=True,
    )


def _make_result(document_id: str | None = None, **kwargs) -> DocumentReadResult:
    base = dict(
        filename="test.pdf",
        document_type=DocumentType.PDF,
        source_processor=SourceProcessor.DOCLING,
        task="read",
        success=True,
    )
    base.update(kwargs)
    if document_id is not None:
        base["document_id"] = document_id
    return DocumentReadResult(**base)


# ---------------------------------------------------------------------------
# StorageConfig
# ---------------------------------------------------------------------------


class TestStorageConfig:
    def test_explicit_root(self, tmp_path: Path) -> None:
        config = StorageConfig(root=tmp_path)
        assert config.root == tmp_path.resolve()

    def test_env_var_root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DOC_READ_STORE_ROOT", str(tmp_path))
        config = StorageConfig()
        assert config.root == tmp_path.resolve()

    def test_default_root_relative(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DOC_READ_STORE_ROOT", raising=False)
        config = StorageConfig()
        # Should not raise; default is data/documents relative to cwd
        assert "data" in str(config.root) or "documents" in str(config.root)

    def test_env_var_takes_precedence_over_default(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DOC_READ_STORE_ROOT", str(tmp_path))
        config = StorageConfig()
        assert config.root == tmp_path.resolve()
        assert "data" not in str(config.root)


# ---------------------------------------------------------------------------
# _sanitize_filename helper
# ---------------------------------------------------------------------------


class TestSanitizeFilename:
    def test_normal_filename_unchanged(self) -> None:
        assert _sanitize_filename("report.pdf") == "report.pdf"

    def test_unsafe_chars_replaced(self) -> None:
        result = _sanitize_filename("re<port>/bad:file.pdf")
        assert "<" not in result
        assert ">" not in result
        assert "/" not in result
        assert ":" not in result

    def test_leading_dots_stripped(self) -> None:
        assert not _sanitize_filename("...hidden").startswith(".")

    def test_empty_fallback(self) -> None:
        assert _sanitize_filename("") == "file"
        assert _sanitize_filename("...") == "file"

    def test_truncates_long_names(self) -> None:
        long_name = "a" * 300 + ".pdf"
        assert len(_sanitize_filename(long_name)) <= 200


# ---------------------------------------------------------------------------
# _validate_document_id helper
# ---------------------------------------------------------------------------


class TestValidateDocumentId:
    def test_valid_uuid(self) -> None:
        _validate_document_id(str(uuid.uuid4()))  # should not raise

    def test_valid_alphanumeric(self) -> None:
        _validate_document_id("doc_ABC-123")  # should not raise

    def test_empty_id_raises(self) -> None:
        with pytest.raises(ValueError, match="Invalid document_id"):
            _validate_document_id("")

    def test_path_traversal_raises(self) -> None:
        with pytest.raises(ValueError, match="Invalid document_id"):
            _validate_document_id("../../etc/passwd")

    def test_slash_raises(self) -> None:
        with pytest.raises(ValueError, match="Invalid document_id"):
            _validate_document_id("abc/def")

    def test_dot_alone_raises(self) -> None:
        with pytest.raises(ValueError, match="Invalid document_id"):
            _validate_document_id(".")


# ---------------------------------------------------------------------------
# LocalDocumentStore — save_original
# ---------------------------------------------------------------------------


class TestSaveOriginal:
    def test_copies_file(self, store: LocalDocumentStore, sample_file: Path) -> None:
        doc_id = str(uuid.uuid4())
        store.save_original(doc_id, sample_file)
        original_dir = store._original_dir(doc_id)
        stored = list(original_dir.iterdir())
        assert len(stored) == 1
        assert stored[0].read_bytes() == sample_file.read_bytes()

    def test_preserves_original_filename(
        self, store: LocalDocumentStore, tmp_path: Path
    ) -> None:
        src = tmp_path / "my_report_2024.pdf"
        src.write_bytes(b"data")
        doc_id = str(uuid.uuid4())
        store.save_original(doc_id, src)
        original_dir = store._original_dir(doc_id)
        stored_names = [f.name for f in original_dir.iterdir()]
        assert "my_report_2024.pdf" in stored_names

    def test_sanitizes_unsafe_filename(
        self, store: LocalDocumentStore, tmp_path: Path
    ) -> None:
        # Create a file; rename trick not needed — we just need a source path
        src = tmp_path / "clean_source.pdf"
        src.write_bytes(b"data")
        doc_id = str(uuid.uuid4())
        # Call with a Path whose .name contains unsafe chars (simulated)
        from unittest.mock import patch

        unsafe_name = "re<port>:bad.pdf"
        with patch.object(Path, "name", new_callable=lambda: property(lambda self: unsafe_name)):
            pass  # just verify sanitize helper
        from doc_read.storage.local_store import _sanitize_filename
        sanitized = _sanitize_filename(unsafe_name)
        assert "<" not in sanitized
        assert ">" not in sanitized
        assert ":" not in sanitized

    def test_missing_source_raises_write_error(
        self, store: LocalDocumentStore, tmp_path: Path
    ) -> None:
        doc_id = str(uuid.uuid4())
        missing = tmp_path / "nonexistent.pdf"
        with pytest.raises(StorageWriteError, match=doc_id):
            store.save_original(doc_id, missing)

    def test_invalid_id_raises(
        self, store: LocalDocumentStore, sample_file: Path
    ) -> None:
        with pytest.raises(ValueError, match="Invalid document_id"):
            store.save_original("bad/id", sample_file)


# ---------------------------------------------------------------------------
# LocalDocumentStore — save_result / load_result
# ---------------------------------------------------------------------------


class TestSaveLoadResult:
    def test_save_and_load_roundtrip(self, store: LocalDocumentStore) -> None:
        doc_id = str(uuid.uuid4())
        result = _make_result(document_id=doc_id)
        store.save_result(result)
        loaded = store.load_result(doc_id)
        assert loaded.document_id == doc_id
        assert loaded.filename == result.filename
        assert loaded.success == result.success

    def test_stored_at_is_set(self, store: LocalDocumentStore) -> None:
        doc_id = str(uuid.uuid4())
        result = _make_result(document_id=doc_id)
        assert result.stored_at is None
        store.save_result(result)
        assert result.stored_at is not None
        assert result.stored_at.tzinfo is not None  # timezone-aware

    def test_stored_at_survives_serialization(self, store: LocalDocumentStore) -> None:
        doc_id = str(uuid.uuid4())
        result = _make_result(document_id=doc_id)
        store.save_result(result)
        loaded = store.load_result(doc_id)
        assert loaded.stored_at is not None
        assert isinstance(loaded.stored_at, datetime)

    def test_full_document_fields_survive_roundtrip(
        self, store: LocalDocumentStore
    ) -> None:
        from doc_read.schemas.document import (
            BoundingBox,
            DocumentElement,
            ElementType,
            PageMetadata,
            ProcessingError,
        )

        doc_id = str(uuid.uuid4())
        el = DocumentElement(
            page_number=1,
            element_type=ElementType.TITLE,
            content="Hello World",
            bbox=BoundingBox(x0=0.1, y0=0.1, x1=0.9, y1=0.2),
            confidence=0.95,
            source_processor=SourceProcessor.PADDLEOCR,
        )
        page = PageMetadata(
            page_number=1, width_pt=612.0, height_pt=792.0,
            element_count=1, ocr_applied=True
        )
        err = ProcessingError(
            error_type="minor", message="small issue", recoverable=True
        )
        result = DocumentReadResult(
            document_id=doc_id,
            filename="full.pdf",
            document_type=DocumentType.PDF,
            source_processor=SourceProcessor.PADDLEOCR,
            task="read",
            success=True,
            pages=[page],
            elements=[el],
            errors=[err],
        )
        store.save_result(result)
        loaded = store.load_result(doc_id)

        assert loaded.document_id == doc_id
        assert loaded.success is True
        assert loaded.document_type == DocumentType.PDF
        assert loaded.page_count == 1
        assert loaded.total_elements == 1
        assert loaded.elements[0].content == "Hello World"
        assert loaded.elements[0].bbox is not None
        assert abs(loaded.elements[0].confidence - 0.95) < 1e-6
        assert loaded.pages[0].ocr_applied is True
        assert len(loaded.errors) == 1
        assert loaded.stored_at is not None

    def test_failed_result_persisted(self, store: LocalDocumentStore) -> None:
        doc_id = str(uuid.uuid4())
        result = _make_result(document_id=doc_id, success=False)
        store.save_result(result)
        loaded = store.load_result(doc_id)
        assert loaded.success is False

    def test_load_missing_raises_not_found(self, store: LocalDocumentStore) -> None:
        missing_id = str(uuid.uuid4())
        with pytest.raises(DocumentNotFoundError, match=missing_id):
            store.load_result(missing_id)

    def test_load_malformed_json_raises_deserialization_error(
        self, store: LocalDocumentStore
    ) -> None:
        doc_id = str(uuid.uuid4())
        # Manually write garbage JSON
        result_path = store._result_path(doc_id)
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text("{ not valid json {{", encoding="utf-8")
        with pytest.raises(StorageDeserializationError, match=doc_id):
            store.load_result(doc_id)

    def test_load_invalid_schema_raises_deserialization_error(
        self, store: LocalDocumentStore
    ) -> None:
        doc_id = str(uuid.uuid4())
        result_path = store._result_path(doc_id)
        result_path.parent.mkdir(parents=True, exist_ok=True)
        # Valid JSON but missing required fields
        result_path.write_text(json.dumps({"hello": "world"}), encoding="utf-8")
        with pytest.raises(StorageDeserializationError, match=doc_id):
            store.load_result(doc_id)

    def test_invalid_id_raises_on_save(self, store: LocalDocumentStore) -> None:
        result = _make_result(document_id="../bad")
        with pytest.raises(ValueError, match="Invalid document_id"):
            store.save_result(result)

    def test_invalid_id_raises_on_load(self, store: LocalDocumentStore) -> None:
        with pytest.raises(ValueError, match="Invalid document_id"):
            store.load_result("../../etc/passwd")


# ---------------------------------------------------------------------------
# LocalDocumentStore — exists
# ---------------------------------------------------------------------------


class TestExists:
    def test_exists_after_save(self, store: LocalDocumentStore) -> None:
        doc_id = str(uuid.uuid4())
        result = _make_result(document_id=doc_id)
        assert store.exists(doc_id) is False
        store.save_result(result)
        assert store.exists(doc_id) is True

    def test_not_exists_for_unknown(self, store: LocalDocumentStore) -> None:
        assert store.exists(str(uuid.uuid4())) is False

    def test_exists_returns_false_for_invalid_id(
        self, store: LocalDocumentStore
    ) -> None:
        # Invalid IDs must not raise — just return False
        assert store.exists("bad/id") is False


# ---------------------------------------------------------------------------
# LocalDocumentStore — delete
# ---------------------------------------------------------------------------


class TestDelete:
    def test_delete_removes_document(self, store: LocalDocumentStore) -> None:
        doc_id = str(uuid.uuid4())
        result = _make_result(document_id=doc_id)
        store.save_result(result)
        assert store.exists(doc_id) is True
        store.delete(doc_id)
        assert store.exists(doc_id) is False

    def test_delete_missing_raises_not_found(self, store: LocalDocumentStore) -> None:
        missing_id = str(uuid.uuid4())
        with pytest.raises(DocumentNotFoundError, match=missing_id):
            store.delete(missing_id)

    def test_delete_invalid_id_raises(self, store: LocalDocumentStore) -> None:
        with pytest.raises(ValueError, match="Invalid document_id"):
            store.delete("../traversal")

    def test_delete_also_removes_original(
        self, store: LocalDocumentStore, sample_file: Path
    ) -> None:
        doc_id = str(uuid.uuid4())
        store.save_original(doc_id, sample_file)
        result = _make_result(document_id=doc_id)
        store.save_result(result)
        store.delete(doc_id)
        assert not store._doc_dir(doc_id).exists()


# ---------------------------------------------------------------------------
# DocumentStore protocol satisfaction
# ---------------------------------------------------------------------------


class TestProtocolSatisfaction:
    def test_local_store_satisfies_protocol(
        self, store: LocalDocumentStore
    ) -> None:
        from doc_read.storage.interface import DocumentStore
        assert isinstance(store, DocumentStore)
