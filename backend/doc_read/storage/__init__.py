"""Storage sub-package for doc_read.

Public API
----------
    from doc_read.storage import DocumentStore, LocalDocumentStore, StorageConfig
    from doc_read.storage.errors import (
        DocumentStoreError,
        DocumentNotFoundError,
        StorageWriteError,
        StorageDeserializationError,
    )
"""

from .errors import (
    DocumentNotFoundError,
    DocumentStoreError,
    StorageDeserializationError,
    StorageWriteError,
)
from .interface import DocumentStore
from .local_store import LocalDocumentStore, StorageConfig

__all__ = [
    # Protocol
    "DocumentStore",
    # Concrete implementation
    "LocalDocumentStore",
    "StorageConfig",
    # Errors
    "DocumentStoreError",
    "DocumentNotFoundError",
    "StorageWriteError",
    "StorageDeserializationError",
]
