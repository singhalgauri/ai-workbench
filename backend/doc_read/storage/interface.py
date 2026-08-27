"""
DocumentStore protocol — the storage abstraction used throughout doc_read.

Any object that implements all five methods structurally satisfies this
protocol; no explicit inheritance is required.  ``LocalDocumentStore`` in
``local_store.py`` is the first concrete implementation.

Storage contract
----------------
* A "document" is identified by a ``document_id`` string (UUID by convention).
* Two artefacts are stored per document:

    1. The **original file** exactly as it was received.
    2. The **processed result** serialised as JSON (``DocumentReadResult``).

* ``document_id`` is the stable, caller-facing identity.  Physical paths are
  an implementation detail and must not leak through this interface.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from doc_read.schemas.document import DocumentReadResult


@runtime_checkable
class DocumentStore(Protocol):
    """Structural protocol for document persistence backends."""

    def save_original(self, document_id: str, source_path: Path) -> None:
        """Copy *source_path* into the store under *document_id*.

        The original filename is preserved (after safe sanitization).
        Raises :class:`~doc_read.storage.errors.StorageWriteError` on failure.
        """
        ...

    def save_result(self, result: DocumentReadResult) -> None:
        """Persist *result* as JSON, keyed by ``result.document_id``.

        Also stamps ``result.stored_at`` to the current UTC time before
        writing so the persisted value reflects the actual write instant.

        Raises :class:`~doc_read.storage.errors.StorageWriteError` on failure.
        """
        ...

    def load_result(self, document_id: str) -> DocumentReadResult:
        """Deserialize and return the stored result for *document_id*.

        Raises :class:`~doc_read.storage.errors.DocumentNotFoundError` if the
        document does not exist.
        Raises :class:`~doc_read.storage.errors.StorageDeserializationError`
        if the stored JSON is malformed or fails Pydantic validation.
        """
        ...

    def exists(self, document_id: str) -> bool:
        """Return ``True`` if *document_id* has a stored result, ``False`` otherwise."""
        ...

    def delete(self, document_id: str) -> None:
        """Remove all artefacts for *document_id* from the store.

        Raises :class:`~doc_read.storage.errors.DocumentNotFoundError` if the
        document does not exist.
        """
        ...
