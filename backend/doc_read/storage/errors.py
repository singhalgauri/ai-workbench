"""
Structured exceptions for the doc_read storage layer.

All storage errors derive from ``DocumentStoreError`` so callers can catch
the whole family with a single ``except`` clause when needed, or catch
specific sub-classes for fine-grained error handling.
"""

from __future__ import annotations


class DocumentStoreError(Exception):
    """Base class for all storage-layer errors."""


class DocumentNotFoundError(DocumentStoreError):
    """Raised when a requested document ID does not exist in the store."""

    def __init__(self, document_id: str) -> None:
        self.document_id = document_id
        super().__init__(f"Document not found: '{document_id}'")


class StorageWriteError(DocumentStoreError):
    """Raised when a write operation to the backing store fails."""

    def __init__(self, document_id: str, reason: str) -> None:
        self.document_id = document_id
        self.reason = reason
        super().__init__(
            f"Failed to write document '{document_id}' to store: {reason}"
        )


class StorageDeserializationError(DocumentStoreError):
    """Raised when stored JSON cannot be parsed or validated as a DocumentReadResult."""

    def __init__(self, document_id: str, reason: str) -> None:
        self.document_id = document_id
        self.reason = reason
        super().__init__(
            f"Failed to deserialize stored result for '{document_id}': {reason}"
        )
