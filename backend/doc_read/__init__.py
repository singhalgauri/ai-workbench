"""
doc_read
========
Document ingestion node for the air-gapped AI workbench.

Public entry point: `doc_read_node`, imported by the top-level orchestrator
graph. Internally this package runs its own small LangGraph subgraph that
classifies the incoming file(s) and routes to whichever local extractor
(Docling / PaddleOCR / local VLM) fits the content, then hands a single
normalized `parsed_content` blob to `doc_write`.

Nothing in this package makes a network call. All model clients are
resolved through backend.shared.model_router, which only ever points at
locally hosted model servers.
"""

from .node import doc_read_node
from .graph import build_doc_read_graph

__all__ = ["doc_read_node", "build_doc_read_graph"]
