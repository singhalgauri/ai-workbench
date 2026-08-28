"""
doc_read's internal subgraph.

    classify_node
        |
        +--> docling_node --------------------+
        |                                      |
        +--> ocr_node --+--> vision_node -----> aggregate_node --> END
        |               |    (only if 'mixed')
        +--> vision_node -+

Exposed to the rest of the codebase as a single compiled node
(`doc_read_node`, see node.py) so the top-level orchestrator graph keeps the
simple shape: orchestrator -> doc_read -> doc_write. Everything above is an
implementation detail local to this package.

Every extractor call is written to the shared, hash-chained audit log
(backend.shared.audit_log) — this is what lets a reviewer later prove which
model/tool touched a given file and in what order, independent of network
monitoring.
"""

from langgraph.graph import StateGraph, END

from .state import DocReadState
from .router import classify_by_path, refine_pdf_classification
from .parser import run_docling
from .ocr.paddle_ocr import run_ocr
from .vision.vlm import run_vision
from .aggregator import aggregate

# Existing shared utilities in the repo — see README for the expected
# minimal interface if either of these doesn't exist yet.
try:
    from shared.audit_log import AuditLogger
    from shared.model_router import resolve_client
    from shared.storage import get_store, index_document
except ImportError:
    from backend.shared.audit_log import AuditLogger
    from backend.shared.model_router import resolve_client
    from backend.shared.storage import get_store, index_document

audit = AuditLogger(component="doc_read")
store = get_store()


def classify_node(state: DocReadState) -> DocReadState:
    file_path = state["file_paths"][0]  # TODO: loop this for multi-file tasks

    # content-addressable ingest: dedups byte-identical files across tasks
    original = store.store_original(file_path)
    state["sha256"] = original["sha256"]

    category = classify_by_path(file_path)

    if category == "pdf_unknown":
        cached = store.get_cached_extraction(original["sha256"], role="docling")
        if cached:
            probe = _load_cached_docling(cached)
        else:
            probe = run_docling(file_path)
            store.store_task_output(
                state["task_id"], original["sha256"], "docling",
                {"text": probe.text, "text_density": probe.text_density, "has_diagrams": probe.has_diagrams},
            )
        category = refine_pdf_classification(probe.text_density, probe.has_diagrams)
        state["docling_output"] = probe

    state["document_category"] = category
    audit.log(state["task_id"], "doc_read.classify", {
        "file": file_path, "sha256": original["sha256"],
        "category": category, "deduped_original": original["deduped"],
    })
    return state


def docling_node(state: DocReadState) -> DocReadState:
    file_path = state["file_paths"][0]
    sha = state["sha256"]

    if state.get("docling_output") is None:
        cached = store.get_cached_extraction(sha, role="docling")
        state["docling_output"] = _load_cached_docling(cached) if cached else run_docling(file_path)

    if not state.get("_docling_cached_hit"):
        entry_hash = audit.log(state["task_id"], "doc_read.docling", {"file": file_path})
        store.store_task_output(
            state["task_id"], sha, "docling",
            {"text": state["docling_output"].text}, extractor_used="docling", audit_hash=entry_hash,
        )
    return state


def ocr_node(state: DocReadState) -> DocReadState:
    file_path = state["file_paths"][0]
    sha = state["sha256"]

    state["ocr_output"] = run_ocr(file_path)
    entry_hash = audit.log(state["task_id"], "doc_read.ocr", {
        "file": file_path, "mean_confidence": state["ocr_output"].mean_confidence,
    })
    store.store_task_output(
        state["task_id"], sha, "ocr",
        {"text": state["ocr_output"].text, "lines": state["ocr_output"].lines},
        extractor_used="paddleocr",
        source_confidence=state["ocr_output"].mean_confidence,
        audit_hash=entry_hash,
    )
    return state


def vision_node(state: DocReadState) -> DocReadState:
    file_path = state["file_paths"][0]
    sha = state["sha256"]

    client = resolve_client(task="vision")  # model auto-selection: picks the loaded VLM
    state["vision_output"] = run_vision(file_path, state.get("user_query", ""), client)
    entry_hash = audit.log(state["task_id"], "doc_read.vision", {"file": file_path, "model": client.model_name})
    store.store_task_output(
        state["task_id"], sha, "vision",
        {"description": state["vision_output"].description, "fields": state["vision_output"].extracted_fields},
        extractor_used=client.model_name,
        audit_hash=entry_hash,
    )
    return state


def aggregate_node(state: DocReadState) -> DocReadState:
    merged = aggregate(
        docling_result=state.get("docling_output"),
        ocr_result=state.get("ocr_output"),
        vision_result=state.get("vision_output"),
    )
    state.update(merged)
    state["next_node"] = "doc_write"

    entry_hash = audit.log(state["task_id"], "doc_read.aggregate", {
        "source_confidence": merged["source_confidence"],
        "sources": merged["parsed_metadata"],
    })
    store.store_task_output(
        state["task_id"], state["sha256"], "parsed_content",
        merged["parsed_content"],
        source_confidence=merged["source_confidence"],
        audit_hash=entry_hash,
    )

    # Opt-in: only join the permanent knowledge base if the task says so.
    # A one-off "draft an approval note from this scan" doesn't need to
    # become permanently searchable; an SOP/manual explicitly ingested for
    # the KB does.
    if state.get("index_to_kb"):
        index_document(
            state["task_id"], state["sha256"], merged["parsed_content"],
            metadata={"category": state["document_category"], **merged["parsed_metadata"]},
        )

    return state


def _load_cached_docling(cached_path: str):
    """Rehydrate a minimal docling-like result from a prior cached extraction."""
    import json
    from .parser import DoclingResult
    data = json.loads(open(cached_path).read())
    return DoclingResult(
        text=data["text"], tables=[], text_density=data.get("text_density", 1.0),
        has_diagrams=data.get("has_diagrams", False), raw={},
    )


def route_after_classify(state: DocReadState) -> str:
    return {
        "digital_text": "docling_node",
        "scanned": "ocr_node",
        "mixed": "ocr_node",       # picks up vision_node afterwards, see route_after_ocr
        "visual": "vision_node",
        "unknown": "ocr_node",     # safest fallback rather than failing the task
    }[state["document_category"]]


def route_after_ocr(state: DocReadState) -> str:
    if state["document_category"] == "mixed":
        return "vision_node"
    return "aggregate_node"


def build_doc_read_graph():
    graph = StateGraph(DocReadState)

    graph.add_node("classify_node", classify_node)
    graph.add_node("docling_node", docling_node)
    graph.add_node("ocr_node", ocr_node)
    graph.add_node("vision_node", vision_node)
    graph.add_node("aggregate_node", aggregate_node)

    graph.set_entry_point("classify_node")

    graph.add_conditional_edges(
        "classify_node",
        route_after_classify,
        {
            "docling_node": "docling_node",
            "ocr_node": "ocr_node",
            "vision_node": "vision_node",
        },
    )

    graph.add_edge("docling_node", "aggregate_node")

    graph.add_conditional_edges(
        "ocr_node",
        route_after_ocr,
        {
            "vision_node": "vision_node",
            "aggregate_node": "aggregate_node",
        },
    )

    graph.add_edge("vision_node", "aggregate_node")
    graph.add_edge("aggregate_node", END)

    return graph.compile()
