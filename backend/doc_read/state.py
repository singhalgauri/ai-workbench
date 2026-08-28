"""
State schema for doc_read.

This is a slice of the larger orchestrator state (TypedDict), so it can be
merged straight into the parent graph's state without a translation layer.
Keep every field optional (total=False) — nodes only fill in what they touch,
and LangGraph merges partial updates back into the shared state.
"""

from typing import TypedDict, Literal, List, Dict, Any, Optional

DocumentCategory = Literal[
    "digital_text",  # DOCX/PPTX/XLSX/TXT or a PDF with a real text layer
    "scanned",       # scanned page / photo of printed text, no text layer
    "visual",        # drawing, P&ID, schematic, nameplate photo — needs a VLM
    "mixed",         # scanned page with an embedded diagram/photo
    "unknown",
]


class DocReadState(TypedDict, total=False):
    # --- inbound from orchestrator ---
    task_id: str
    user_query: str
    file_paths: List[str]
    task_type: str  # "read" | "read_and_write" | ...
    index_to_kb: bool  # opt-in: permanently index this doc into the RAG knowledge base

    # --- doc_read internal working state ---
    sha256: str
    document_category: DocumentCategory
    docling_output: Optional[Any]   # parser.DoclingResult
    ocr_output: Optional[Any]       # ocr.paddle_ocr.OCRResult
    vision_output: Optional[Any]    # vision.vlm.VisionResult

    # --- unified output handed to doc_write ---
    parsed_content: str
    parsed_metadata: Dict[str, Any]
    source_confidence: float

    # --- control / audit ---
    audit_trail: List[Dict[str, Any]]
    error: Optional[str]
    next_node: str