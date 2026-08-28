from typing import TypedDict, Optional, List, Dict, Annotated
import operator

class AgentState(TypedDict, total=False):
    task: str                          # The human's original request — set once, never mutated
    user_prompt: str
    file_path: Optional[str]

    # ── Orchestrator & Multi-Step Planning ─────────────────────────────────────
    execution_plan: List[str]          # e.g., ['doc_read', 'coding_agent', 'doc_write']
    current_step_index: int            # Index of current step in execution_plan
    step_models: Dict[str, str]        # Auto-selected model per step

    # ── Git / Repo Context (Coding Pipeline) ───────────────────────────────────
    repo_path: str                     # The real, protected repo — only the merge node ever writes here
    worktree_path: str                 # The isolated checkout the coder actually edits
    branch_name: str                   # agent/<task_id>, cut from main at setup
    base_commit: str                   # The SHA main was at when the branch was cut — the diff anchor
    diff: str                          # git diff base_commit..HEAD — always the whole task, not just last edit

    # ── Inter-Agent Data Context ───────────────────────────────────────────────
    extracted_text: Optional[str]      # From Doc Read / OCR / Vision
    retrieved_context: Optional[str]   # From RAG Knowledge Base
    sop_citations: List[str]

    # ── Coding Pipeline ────────────────────────────────────────────────────────
    generated_code: Optional[str]
    execution_output: Optional[str]
    execution_error: Optional[str]
    test_passed: bool                  # Set by the sandbox; read by the routing function right after
    security_verdict: str              # "clean" | "suspicious" | "malicious"
    security_findings: List[str]       # Human-readable finding strings from code_review_node
    review_feedback: Optional[str]     # Whatever the coder needs to hear before it tries again
    review_passed: bool
    iteration: int                     # Bumped every time the coder runs — caps the retry loop
    retry_count: int

    # ── Deliverables & Quality Gates ───────────────────────────────────────────
    doc_format: Optional[str]          # "docx" | "pptx" | "pdf" | "md" | "txt"
    doc_title: Optional[str]           # Title of document/presentation
    doc_content: Optional[str]         # Full raw or markdown content
    doc_sections: Optional[List[Dict]] # Structured sections/slides for multi-format rendering
    validation_status: str             # "passed" | "failed"
    validation_findings: Optional[List[str]]  # Non-LLM deterministic validation logs/findings
    guardrails_passed: bool
    guardrail_verdict: Optional[str]   # "passed" | "failed" | "warning"
    guardrail_findings: Optional[List[str]]   # Findings from independent guardrail LLM
    artifact_path: Optional[str]
    human_decision: Optional[str]      # Raw human input at the approval gate
    human_approved: bool

    # ── Chat / Conversational Response ─────────────────────────────────────────
    response_text: Optional[str]           # Inline text answer from chat_agent (no artifact)

    # ── Error & Audit ──────────────────────────────────────────────────────────
    error_message: Optional[str]
    execution_history: Annotated[List[Dict[str, str]], operator.add]
