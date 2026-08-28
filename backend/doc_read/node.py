"""
Public entry point for the top-level orchestrator graph.

The orchestrator's graph only needs to know about ONE node called
`doc_read` — it doesn't need to know that internally doc_read runs its own
classify -> {docling | ocr | vision} -> aggregate subgraph. That whole
subgraph is compiled once at import time and re-invoked synchronously here.
"""

from .state import DocReadState
from .graph import build_doc_read_graph

_compiled_doc_read_graph = build_doc_read_graph()


def doc_read_node(state: DocReadState) -> DocReadState:
    """
    Wire this into the top-level graph exactly like any other node:

        from backend.doc_read import doc_read_node
        graph.add_node("doc_read", doc_read_node)
        graph.add_edge("doc_read", "doc_write")

    Input requirements (fields the orchestrator must have set already):
        state["task_id"]     — for audit chaining
        state["file_paths"]  — at least one path to a file on local disk
        state["user_query"]  — used as extra grounding context for the VLM

    On return, state["parsed_content"] holds the unified text that
    doc_write should draft from, and state["next_node"] == "doc_write".
    """
    state.setdefault("audit_trail", [])

    try:
        return _compiled_doc_read_graph.invoke(state)
    except Exception as exc:  # noqa: BLE001 — surface the failure to the orchestrator, don't crash the run
        state["error"] = f"doc_read failed: {exc}"
        state["next_node"] = "clarification_node"
        return state
