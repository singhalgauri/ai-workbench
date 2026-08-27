"""
Filesystem-backed DocumentStore implementation.

Layout
------
::

    <root>/
    └── <document_id>/
        ├── original/
        │   └── <sanitized-original-filename>
        └── processed/
            └── document.json

Configuration
-------------
The storage root is resolved from the ``DOC_READ_STORE_ROOT`` environment
variable.  If the variable is not set, it falls back to ``data/documents``
relative to the current working directory.  Pass an explicit ``root`` to
``LocalDocumentStore`` to override both.

Security
--------
* ``document_id`` values are validated: only alphanumeric characters, hyphens,
  and underscores are permitted, preventing path-traversal attacks.
* Original filenames are sanitised with :func:`_sanitize_filename` before being
  written to disk.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from doc_read.schemas.document import DocumentReadResult
from doc_read.storage.errors import (
    DocumentNotFoundError,
    StorageDeserializationError,
    StorageWriteError,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_PROCESSED_DIR = "processed"
_ORIGINAL_DIR = "original"
_RESULT_FILENAME = "document.json"

# Only allow UUID-style IDs (hex + hyphens) and simple alphanumeric-underscore IDs.
_VALID_ID_RE = re.compile(r"^[a-zA-Z0-9_-]+$")

# Characters that are unsafe in filenames across Linux / macOS / Windows.
_UNSAFE_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


class StorageConfig:
    """Lightweight storage configuration.

    Attributes:
        root: Absolute path to the document store root directory.
    """

    DEFAULT_ENV_VAR = "DOC_READ_STORE_ROOT"
    DEFAULT_RELATIVE_ROOT = Path("data") / "documents"

    def __init__(self, root: str | Path | None = None) -> None:
        if root is not None:
            self.root = Path(root).resolve()
        else:
            env_root = os.environ.get(self.DEFAULT_ENV_VAR)
            if env_root:
                self.root = Path(env_root).resolve()
            else:
                self.root = (Path.cwd() / self.DEFAULT_RELATIVE_ROOT).resolve()

    def __repr__(self) -> str:  # pragma: no cover
        return f"StorageConfig(root={self.root!r})"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_document_id(document_id: str) -> None:
    """Raise ``ValueError`` if *document_id* contains unsafe characters."""
    if not document_id or not _VALID_ID_RE.match(document_id):
        raise ValueError(
            f"Invalid document_id {document_id!r}: only alphanumeric characters, "
            "hyphens, and underscores are allowed."
        )


def _sanitize_filename(name: str) -> str:
    """Return a filesystem-safe version of *name*.

    * Strips leading/trailing whitespace and dots.
    * Replaces unsafe characters with underscores.
    * Truncates to 200 characters to stay well under OS limits.
    * Falls back to ``file`` if the result would be empty.
    """
    sanitized = _UNSAFE_FILENAME_CHARS_RE.sub("_", name)
    sanitized = sanitized.strip(". ")
    sanitized = sanitized[:200]
    return sanitized or "file"


# ---------------------------------------------------------------------------
# LocalDocumentStore
# ---------------------------------------------------------------------------


class LocalDocumentStore:
    """Filesystem-backed implementation of the ``DocumentStore`` protocol.

    Args:
        root: Root directory for document storage.  Defaults to
              ``StorageConfig().root`` when omitted.
    """

    def __init__(self, root: str | Path | None = None) -> None:
        self._config = StorageConfig(root)
        self._root = self._config.root

    # ------------------------------------------------------------------
    # Internal path helpers
    # ------------------------------------------------------------------

    def _doc_dir(self, document_id: str) -> Path:
        _validate_document_id(document_id)
        return self._root / document_id

    def _original_dir(self, document_id: str) -> Path:
        return self._doc_dir(document_id) / _ORIGINAL_DIR

    def _processed_dir(self, document_id: str) -> Path:
        return self._doc_dir(document_id) / _PROCESSED_DIR

    def _result_path(self, document_id: str) -> Path:
        return self._processed_dir(document_id) / _RESULT_FILENAME

    # ------------------------------------------------------------------
    # Protocol implementation
    # ------------------------------------------------------------------

    def save_original(self, document_id: str, source_path: Path) -> None:
        """Copy *source_path* into ``<root>/<document_id>/original/``."""
        _validate_document_id(document_id)
        source_path = Path(source_path)

        if not source_path.exists():
            raise StorageWriteError(
                document_id,
                f"Source file does not exist: {source_path}",
            )

        safe_name = _sanitize_filename(source_path.name)
        dest_dir = self._original_dir(document_id)

        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_path = dest_dir / safe_name
            shutil.copy2(source_path, dest_path)
        except OSError as exc:
            raise StorageWriteError(
                document_id,
                f"Could not copy original file: {exc}",
            ) from exc

        logger.debug(
            "save_original: '%s' → %s", document_id, dest_path
        )

    def save_result(self, result: DocumentReadResult) -> None:
        """Stamp ``stored_at`` and write *result* as JSON.

        The ``stored_at`` timestamp is set to the current UTC time
        immediately before writing so it reflects the actual persistence
        instant.
        """
        document_id = result.document_id
        _validate_document_id(document_id)

        # Stamp with current UTC time (timezone-aware).
        result.stored_at = datetime.now(timezone.utc)

        processed_dir = self._processed_dir(document_id)
        result_path = self._result_path(document_id)

        try:
            processed_dir.mkdir(parents=True, exist_ok=True)
            result_path.write_text(
                result.model_dump_json(indent=2), encoding="utf-8"
            )
        except OSError as exc:
            raise StorageWriteError(
                document_id,
                f"Could not write result JSON: {exc}",
            ) from exc

        logger.debug("save_result: '%s' → %s", document_id, result_path)

    def load_result(self, document_id: str) -> DocumentReadResult:
        """Load and validate the stored result for *document_id*."""
        _validate_document_id(document_id)
        result_path = self._result_path(document_id)

        if not result_path.exists():
            raise DocumentNotFoundError(document_id)

        try:
            raw = result_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageDeserializationError(
                document_id,
                f"Could not read result file: {exc}",
            ) from exc

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise StorageDeserializationError(
                document_id,
                f"Result file is not valid JSON: {exc}",
            ) from exc

        try:
            return DocumentReadResult.model_validate(data)
        except ValidationError as exc:
            raise StorageDeserializationError(
                document_id,
                f"Result JSON failed Pydantic validation: {exc}",
            ) from exc

    def exists(self, document_id: str) -> bool:
        """Return ``True`` if a stored result exists for *document_id*."""
        try:
            _validate_document_id(document_id)
        except ValueError:
            return False
        return self._result_path(document_id).exists()

    def delete(self, document_id: str) -> None:
        """Remove the entire ``<root>/<document_id>/`` directory tree."""
        _validate_document_id(document_id)
        doc_dir = self._doc_dir(document_id)

        if not doc_dir.exists():
            raise DocumentNotFoundError(document_id)

        try:
            shutil.rmtree(doc_dir)
        except OSError as exc:
            raise StorageWriteError(
                document_id,
                f"Could not delete document directory: {exc}",
            ) from exc

        logger.debug("delete: removed '%s'", document_id)
