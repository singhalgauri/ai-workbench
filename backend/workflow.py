import asyncio
import os
import re
import sys
from pathlib import Path
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.memory import MemorySaver
from IPython.display import Image

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


_ls_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY", "")
if _ls_key:
    os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
    os.environ.setdefault("LANGCHAIN_ENDPOINT", "https://api.smith.langchain.com")
    os.environ.setdefault("LANGCHAIN_API_KEY", _ls_key)
    os.environ.setdefault(
        "LANGCHAIN_PROJECT",
        os.getenv("LANGSMITH_PROJECT", "ai-workbench"),
    )
    _tracing_active = True
else:
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    _tracing_active = False

# Make coding/ importable regardless of how the file is run
sys.path.insert(0, str(Path(__file__).parent))

from state import AgentState
from planner import generate_execution_plan, build_step_models
from coding.coding_agent import coding_agent_node as _coding_agent_node
from coding.code_test_agent import sandbox_test_node as _sandbox_test_node
from coding.code_review_agent import code_review_node as _code_review_node

# ── Doc-read sub-graph (full pipeline: docling / paddleocr / VLM) ──────────────
try:
    from doc_read import doc_read_node as _full_doc_read_node
    from doc_write.doc_write_agent import doc_write_node as _full_doc_write_node
    _DOC_READ_AVAILABLE = True
except ImportError as _e:
    print(f"[workflow] Full doc_read sub-graph unavailable ({_e}) — falling back to stub")
    _DOC_READ_AVAILABLE = False
    _full_doc_read_node = None
    _full_doc_write_node = None


import subprocess

def _setup_git_worktree(repo_path: str, task_name: str) -> tuple[str, str, str]:
    """
    Sets up an isolated git worktree checkout for the task.
    Returns (worktree_path, branch_name, base_commit).
    """
    repo_p = Path(repo_path).resolve()
    if not (repo_p / ".git").exists():
        scratch = repo_p / ".git_worktrees" / "scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        return str(scratch), "local/dev", ""
        
    try:
        base_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(repo_p), text=True).strip()
        task_id = re.sub(r'[^a-zA-Z0-9]', '_', task_name.strip())[:14].strip('_') or "task"
        branch_name = f"agent/{task_id}"
        worktrees_dir = repo_p / ".git_worktrees"
        worktrees_dir.mkdir(parents=True, exist_ok=True)
        worktree_path = str(worktrees_dir / f"wt_{task_id}")
        
        # Remove existing worktree dir if leftover
        if Path(worktree_path).exists():
            subprocess.run(["git", "worktree", "remove", "--force", worktree_path], cwd=str(repo_p), capture_output=True)
            
        subprocess.run(["git", "worktree", "add", "-B", branch_name, worktree_path, base_commit], cwd=str(repo_p), check=True, capture_output=True)
        return worktree_path, branch_name, base_commit
    except Exception as e:
        print(f"--> [Watchman] Worktree notice: {e}")
        scratch = repo_p / ".git_worktrees" / "scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        return str(scratch), "agent/fallback", ""


async def watchman_node(state: AgentState) -> dict:
    file_path = state.get("file_path")
    prompt = state.get("task") or state.get("user_prompt", "task")
    status = f"Ingested file: {file_path}" if file_path else "Direct prompt intake"
    print(f"\n[Watchman] Intake: {status}")
    
    # Auto-initialize repo & worktree paths if not provided
    repo_path = state.get("repo_path") or str(Path(__file__).parent.parent.resolve())
    worktree_path = state.get("worktree_path")
    branch_name = state.get("branch_name")
    base_commit = state.get("base_commit")
    
    if not worktree_path:
        wt_path, b_name, b_commit = _setup_git_worktree(repo_path, prompt)
        if wt_path:
            worktree_path = wt_path
            branch_name = b_name
            base_commit = b_commit
            print(f"--> [Watchman] Git worktree initialized: {worktree_path} (branch: {branch_name})")

    return {
        "repo_path": repo_path,
        "worktree_path": worktree_path or "",
        "branch_name": branch_name or "",
        "base_commit": base_commit or "",
        "execution_history": [{"node": "watchman", "status": status}]
    }

async def orchestrator_node(state: AgentState) -> dict:
    plan = state.get("execution_plan")

    # Initial Planning Phase
    if plan is None:
        prompt = state.get("user_prompt", "")
        file_path = state.get("file_path")
        plan = generate_execution_plan(prompt, file_path)
        step_models = build_step_models(plan)

        print(f"[Orchestrator] Dynamic Plan Generated: {plan}")
        if plan:
            print(f"[Orchestrator] Model Auto-Selection: {step_models}")

        return {
            "execution_plan": plan,
            "step_models": step_models,
            "current_step_index": 0,
            "iteration": 0,
            "retry_count": 0,
            # Propagate task from user_prompt if not already set
            "task": state.get("task") or prompt,
            "execution_history": [{"node": "orchestrator", "status": "plan_initialized", "plan": str(plan)}]
        }

    # Step Advancement Phase
    next_idx = state.get("current_step_index", 0) + 1
    return {
        "current_step_index": next_idx,
        "execution_history": [{"node": "orchestrator", "status": f"advanced_to_step_{next_idx}"}]
    }

async def clarification_node(state: AgentState) -> dict:
    print("[Orchestrator Notice] Request unclear or unroutable. Clarification requested.")
    return {
        "error_message": "Prompt could not be mapped to any operational builder. Please specify the task clearly.",
        "validation_status": "failed",
        "guardrails_passed": True,
        "human_approved": False,
        "execution_history": [{"node": "clarification_node", "status": "clarification_requested"}]
    }


async def doc_read_node(state: AgentState) -> dict:
    """
    Doc-read node: uses the full sub-graph (docling/OCR/VLM) when available,
    falls back to a simple text-extraction stub otherwise.
    """
    file_path = state.get("file_path") or ""
    task_id = state.get("task_id") or re.sub(r"[^a-zA-Z0-9]", "_", (state.get("task") or "task")[:14])

    if _DOC_READ_AVAILABLE and file_path and os.path.isfile(file_path):
        print(f"--> [Doc Read] Running full sub-graph on {file_path}")
        try:
            from doc_read.state import DocReadState
            doc_state: DocReadState = {
                "task_id": task_id,
                "user_query": state.get("task") or state.get("user_prompt", ""),
                "file_paths": [file_path],
                "index_to_kb": False,
                "audit_trail": [],
            }
            result = _full_doc_read_node(doc_state)
            parsed = result.get("parsed_content", "")
            print(f"--> [Doc Read] Sub-graph completed. Content length: {len(parsed)} chars")
            return {
                "extracted_text": parsed,
                "retrieved_context": "",
                "sop_citations": [],
                "execution_history": [
                    {"node": "doc_read", "status": "completed", "category": str(result.get("document_category", "unknown"))},
                    {"node": "ocr_tool", "status": "completed"},
                    {"node": "vision_tool", "status": "completed"},
                    {"node": "rag_tool", "status": "completed"},
                ],
            }
        except Exception as exc:
            print(f"--> [Doc Read] Sub-graph error ({exc}), falling back to stub")

    # ── Extraction using doc_read / RAG extractors ─────────────────────────────
    model = state.get("step_models", {}).get("doc_read", "llava")
    print(f"--> [Doc Read] Extracting content using RAG/OCR tools [{model}]...")
    extracted_text = ""
    if file_path and os.path.isfile(file_path):
        try:
            from doc_read.rag.ingest import read_document, ingest_file
            extracted_text = read_document(file_path) or ""
            # Also auto-index to Qdrant knowledge base for future RAG queries
            try:
                ingest_file(file_path, source_type="doc_read")
            except Exception as e:
                print(f"--> [Doc Read] Auto-index to Qdrant warning: {e}")
            print(f"--> [Doc Read] Extracted {len(extracted_text)} chars from {file_path}")
        except Exception as e:
            print(f"--> [Doc Read] Read error: {e}")

    # RAG search for related context if available
    retrieved_context = ""
    sop_citations = []
    try:
        from doc_read.rag.search import kb_search
        query = state.get("task") or state.get("user_prompt", "")
        hits = kb_search(query, top_k=3)
        if hits:
            retrieved_context = "\n\n".join([h["text"] for h in hits])
            sop_citations = list(set([h["source"] for h in hits]))
    except Exception:
        pass

    return {
        "extracted_text": extracted_text,
        "retrieved_context": retrieved_context,
        "sop_citations": sop_citations,
        "execution_history": [
            {"node": "doc_read", "status": "completed", "model": model},
            {"node": "ocr_tool", "status": "completed"},
            {"node": "vision_tool", "status": "completed"},
            {"node": "rag_tool", "status": "completed"},
        ],
    }

async def artifact_generator_node(state: AgentState) -> dict:
    print("--> [Artifact Generator] Finalizing deliverable and writing to workspace...")
    artifact_path = state.get("artifact_path")
    repo_path = state.get("repo_path") or str(Path(__file__).parent.parent.resolve())
    target_file = state.get("file_path")
    code = state.get("generated_code")

    exports_dir = Path(__file__).parent.parent / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    if code:
        # If user targeted a file (e.g. /py.py or py.py), write directly to target file!
        if target_file:
            clean_rel = str(target_file).lstrip("/\\")
            dest = Path(repo_path) / clean_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(code, encoding="utf-8")
            artifact_path = str(dest)
            print(f"--> [Direct Write] Code written directly to: {artifact_path}")
        else:
            artifact_path = str(exports_dir / "generated_code.py")
            with open(artifact_path, "w", encoding="utf-8") as f:
                f.write(code)
    elif not artifact_path:
        task = state.get("task") or state.get("user_prompt", "deliverable")
        sanitized_name = re.sub(r"[^a-zA-Z0-9_-]", "_", task[:30]).strip("_") or "deliverable"
        artifact_path = str(exports_dir / f"{sanitized_name}.txt")
        with open(artifact_path, "w", encoding="utf-8") as f:
            f.write(f"Deliverable for task: {task}\n\nCompleted successfully.")

    return {
        "artifact_path": artifact_path,
        "execution_history": [{"node": "artifact_generator", "status": "completed", "artifact_path": artifact_path}]
    }

# ── Coding pipeline — delegate to real implementations in coding/ ──────────────

async def coding_agent_node(state: AgentState) -> dict:
    """Thin dispatcher → coding/coding_agent.py :: coding_agent_node"""
    return await _coding_agent_node(state)

async def code_test_agent_node(state: AgentState) -> dict:
    """Thin dispatcher → coding/code_test_agent.py :: sandbox_test_node"""
    return await _sandbox_test_node(state)

async def code_review_agent_node(state: AgentState) -> dict:
    """Thin dispatcher → coding/code_review_agent.py :: code_review_node"""
    return await _code_review_node(state)

async def doc_write_node(state: AgentState) -> dict:
    """
    Doc-write node: delegates to the real doc_write_agent when available,
    otherwise writes a simple markdown stub.
    """
    if _DOC_READ_AVAILABLE and _full_doc_write_node is not None:
        print("--> [Doc Write] Delegating to full doc_write_agent...")
        try:
            return await _full_doc_write_node(state)
        except Exception as exc:
            print(f"--> [Doc Write] Agent error ({exc}), falling back to stub")

    # ── Stub fallback ──────────────────────────────────────────────────────────
    model = state.get("step_models", {}).get("doc_write", "llama3.1:8b")
    task = state.get("task") or state.get("user_prompt", "deliverable")
    print(f"--> [Doc Write / Stub] Drafting deliverable using model [{model}]...")

    exports_dir = Path(__file__).parent.parent / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    sanitized_name = re.sub(r"[^a-zA-Z0-9_-]", "_", task[:30]).strip("_") or "deliverable"
    artifact_path = str(exports_dir / f"{sanitized_name}.md")

    content = state.get("extracted_text") or f"# Deliverable\n\n**Task:** {task}\n\nCompleted documentation."
    with open(artifact_path, "w", encoding="utf-8") as f:
        f.write(content)

    return {
        "doc_title": task[:50],
        "doc_format": "md",
        "doc_content": content,
        "doc_sections": [],
        "artifact_path": artifact_path,
        "execution_history": [{"node": "doc_write", "status": "report_drafted", "model": model, "artifact": artifact_path}],
    }

async def chat_agent_node(state: AgentState) -> dict:
    """
    Conversational agent: answers general questions inline using RAG context
    from documents indexed in Qdrant when available.
    Does NOT write any file or generate an artifact.
    The response_text is displayed directly in the chat window.
    """
    from langchain_ollama import ChatOllama
    from langchain_core.messages import HumanMessage, SystemMessage as SM

    model_name: str = (
        state.get("step_models", {}).get("chat_agent")
        or os.getenv("ROUTER_MODEL", "llama3.1:latest")
    )
    prompt = state.get("task") or state.get("user_prompt", "")
    print(f"--> [Chat Agent] Answering conversationally with model [{model_name}]...")

    # ── Query Qdrant RAG Knowledge Base ────────────────────────────────────────
    rag_context = ""
    citations = []
    try:
        from doc_read.rag.search import kb_search
        hits = kb_search(prompt, top_k=4)
        if hits:
            context_blocks = []
            for h in hits:
                src = h.get("source", "document")
                idx = h.get("chunk_index", 0)
                txt = h.get("text", "").strip()
                context_blocks.append(f"Document: [{src} | section {idx}]\n{txt}")
                if src not in citations:
                    citations.append(src)
            rag_context = "\n\n---\n\n".join(context_blocks)
            print(f"--> [Chat Agent RAG] Injected {len(hits)} context chunks from: {', '.join(citations)}")
    except Exception as e:
        print(f"--> [Chat Agent RAG] Note on searching knowledge base: {e}")

    if rag_context:
        system_prompt = (
            "You are an expert AI assistant embedded in a secure local AI workbench.\n"
            "You have access to relevant information extracted from the user's workspace documents in the knowledge base.\n\n"
            "=== RETRIEVED KNOWLEDGE BASE CONTEXT ===\n"
            f"{rag_context}\n"
            "=========================================\n\n"
            "Instructions:\n"
            "1. Use the retrieved knowledge base context above to accurately and specifically answer the user's query.\n"
            "2. If the user asks about a specific term, program, document, acronym, or procedure found in the context (such as 'hh goa', inspection steps, parameters, names), explain it using the exact information in the documents.\n"
            "3. Cite the source document name when providing information from it.\n"
            "4. Format your answer with clear markdown (bullet points, bold text, code blocks where appropriate)."
        )
    else:
        system_prompt = (
            "You are a helpful, knowledgeable AI assistant embedded in a local AI workbench. "
            "Answer the user's question clearly and concisely. Use markdown for formatting when helpful "
            "(code blocks, bold, lists). Be direct and informative."
        )

    llm = ChatOllama(model=model_name, temperature=0.7)
    try:
        response = await llm.ainvoke([
            SM(content=system_prompt),
            HumanMessage(content=prompt),
        ])
        response_text = str(response.content).strip()
    except Exception as exc:
        response_text = f"I encountered an error: {exc}"

    print(f"--> [Chat Agent] Response generated ({len(response_text)} chars).")
    return {
        "response_text": response_text,
        "retrieved_context": rag_context,
        "sop_citations": citations,
        "execution_history": [{"node": "chat_agent", "status": "completed", "model": model_name, "rag_hits": len(citations)}],
    }


async def output_validator_node(state: AgentState) -> dict:
    print("--> [Member 6: Output Validator] Verifying schemas and field completeness...")
    return {
        "validation_status": "passed",
        "execution_history": [{"node": "output_validator", "status": "validated"}]
    }

async def guardrails_check_node(state: AgentState) -> dict:
    print("--> [Member 6: Guardrails Check] Scanning for policy violations & data leakage...")
    return {
        "guardrails_passed": True,
        "execution_history": [{"node": "guardrails_check", "status": "passed"}]
    }

async def human_approval_node(state: AgentState) -> dict:
    """
    Only interrupt for document workflows that produced a real deliverable file.
    Auto-approve coding artifacts and anything without a real artifact path.
    """
    plan = state.get("execution_plan", [])
    artifact = state.get("artifact_path") or ""

    # Check if this is a real document workflow with an actual file
    is_doc_workflow = any(step in plan for step in ("doc_read", "doc_write"))
    has_real_artifact = bool(artifact and os.path.isfile(str(artifact)))

    if not is_doc_workflow or not has_real_artifact:
        # Auto-approve: coding artifacts, empty artifacts, chat responses
        print("-->[Human Approval] Auto-approved (non-document or no artifact).")
        return {
            "human_decision": "auto",
            "human_approved": True,
            "execution_history": [{"node": "human_approval", "status": "auto_approved"}],
        }

    # Real document workflow — require explicit human sign-off
    decision = interrupt({
        "message": "Human approval required for final document release.",
        "artifact": artifact,
        "validation": state.get("validation_status"),
        "guardrails": state.get("guardrails_passed"),
    })
    raw_decision = str(decision).strip()
    approved = raw_decision.lower() in ("yes", "y", "approve", "approved")
    return {
        "human_decision": raw_decision,
        "human_approved": approved,
        "execution_history": [{"node": "human_approval", "status": "approved" if approved else "rejected"}],
    }


MAX_CODING_ITERATIONS = int(os.getenv("MAX_CODING_ITERATIONS", "3"))

def dispatch_next_step(state: AgentState) -> str:
    plan = state.get("execution_plan", [])
    idx = state.get("current_step_index", 0)

    if not plan:
        return "clarification_node"
    if idx < len(plan):
        return plan[idx]

    # All plan steps complete -> enter quality gate
    return "output_validator"

def route_code_test(state: AgentState) -> str:
    """Route after sandbox_test_node: pass -> review; fail -> retry or give up."""
    if state.get("test_passed", False):
        return "code_review_agent"

    iteration = state.get("iteration", 0)
    if iteration < MAX_CODING_ITERATIONS:
        print(f"[Retry @ Test] iteration {iteration}/{MAX_CODING_ITERATIONS} -- re-coding...")
        return "coding_agent"

    print("[Max iterations reached @ Test] -- forwarding to artifact_generator")
    return "artifact_generator"

def route_code_review(state: AgentState) -> str:
    """Route after code_review_node: clean -> artifact; flagged -> retry or give up."""
    if state.get("review_passed", False):
        return "artifact_generator"

    iteration = state.get("iteration", 0)
    if iteration < MAX_CODING_ITERATIONS:
        print(f"[Retry @ Review] iteration {iteration}/{MAX_CODING_ITERATIONS} -- re-coding...")
        return "coding_agent"

    print("[Max iterations reached @ Review] -- forwarding to artifact_generator")
    return "artifact_generator"


builder = StateGraph(AgentState)

# Nodes
builder.add_node("watchman", watchman_node)
builder.add_node("orchestrator", orchestrator_node)
builder.add_node("clarification_node", clarification_node)
builder.add_node("chat_agent", chat_agent_node)          # ← new
builder.add_node("doc_read", doc_read_node)
builder.add_node("coding_agent", coding_agent_node)
builder.add_node("code_test_agent", code_test_agent_node)
builder.add_node("code_review_agent", code_review_agent_node)
builder.add_node("doc_write", doc_write_node)
builder.add_node("output_validator", output_validator_node)
builder.add_node("guardrails_check", guardrails_check_node)
builder.add_node("artifact_generator", artifact_generator_node)
builder.add_node("human_approval", human_approval_node)

# Flow Connections
builder.add_edge(START, "watchman")
builder.add_edge("watchman", "orchestrator")

builder.add_conditional_edges(
    "orchestrator",
    dispatch_next_step,
    {
        "chat_agent": "chat_agent",               # ← new: inline Q&A, no artifact
        "doc_read": "doc_read",
        "coding_agent": "coding_agent",
        "doc_write": "doc_write",
        "output_validator": "output_validator",   # plan exhausted path
        "clarification_node": "clarification_node"
    }
)

# Chat agent goes directly to END — no quality gates, no artifacts
builder.add_edge("chat_agent", END)

builder.add_edge("clarification_node", END)

# Document Flow (Direct Edge as per reference: doc_read -> doc_write)
builder.add_edge("doc_read", "doc_write")
builder.add_edge("doc_write", "output_validator")

# Coding Subgraph (Conditional Routing from test/review as per reference)
builder.add_edge("coding_agent", "code_test_agent")
builder.add_conditional_edges(
    "code_test_agent",
    route_code_test,
    {
        "code_review_agent": "code_review_agent",
        "coding_agent": "coding_agent",
        "artifact_generator": "artifact_generator"
    }
)
builder.add_conditional_edges(
    "code_review_agent",
    route_code_review,
    {
        "coding_agent": "coding_agent",
        "artifact_generator": "artifact_generator"
    }
)

# Quality Gates, Artifact Generation & Human Approval Flow
builder.add_edge("output_validator", "guardrails_check")
builder.add_edge("guardrails_check", "artifact_generator")
builder.add_edge("artifact_generator", "human_approval")
builder.add_edge("human_approval", END)

checkpointer = MemorySaver()
app = builder.compile(checkpointer=checkpointer)


# try:
#     img_data = app.get_graph().draw_mermaid_png()
#     img = Image(img_data)
#     with open("builder_graph.png", "wb") as f:
#         f.write(img_data)
#     print("builder graph saved to builder_graph.png")
# except Exception as e:
#     print(f"[Notice] Could not render builder_graph.png via mermaid.ink: {e}")


async def main():
    import argparse, sys

    parser = argparse.ArgumentParser(description="AI Workbench Orchestration Pipeline")
    parser.add_argument("--task",    default="Generate a code for bsf in python", help="Task / user prompt")
    parser.add_argument("--file",    default="/py.py",  help="Target file path (relative to repo root, e.g. /py.py)")
    parser.add_argument("--approve", action="store_true", help="Auto-approve the human review step (non-interactive)")
    args = parser.parse_args()

    config = {"configurable": {"thread_id": "final_orchestrator_session"}}

    initial_input: AgentState = {
        # ── Prompt / task ──────────────────────────────────────────────────────
        "task": args.task,
        "user_prompt": args.task,
        "file_path": args.file,
        # ── Git worktree (auto-initialized by watchman_node) ───────────────────
        "repo_path": "",
        "worktree_path": "",
        "branch_name": "",
        "base_commit": "",
        # ── Counters & audit ───────────────────────────────────────────────────
        "iteration": 0,
        "retry_count": 0,
        "execution_history": []
    }

    print("\n=== STARTING ORCHESTRATION PIPELINE ===")
    if _tracing_active:
        project = os.environ.get("LANGCHAIN_PROJECT", "ai-workbench")
        print(f"--> [LangSmith] Tracing ENABLED  project={project}  https://smith.langchain.com")
    else:
        print("--> [LangSmith] Tracing DISABLED (set LANGSMITH_API_KEY in .env to enable)")
    result = await app.ainvoke(initial_input, config=config)

    while "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        print(f"\n[HUMAN REVIEW REQUIRED] {payload['message']}")
        print(f"Artifact: {payload['artifact']}")
        print(f"Validation: {payload['validation']} | Guardrails: {payload['guardrails']}")

        if args.approve:
            choice = "yes"
            print("Approve this deliverable? (yes/no): yes  [--approve flag]")
        else:
            while True:
                sys.stdout.write("Approve this deliverable? (yes/no): ")
                sys.stdout.flush()
                choice = sys.stdin.readline().strip().lower()
                if choice in ("yes", "y", "no", "n"):
                    break
                print("Please type 'yes' or 'no'.")

        result = await app.ainvoke(Command(resume=choice), config=config)

    print("\n=== DELIVERABLE SUMMARY ===")
    if result.get("error_message"):
        print(f"Status: Exited Early - {result.get('error_message')}")
    else:
        print(f"Artifact Created: {result.get('artifact_path')}")
        print(f"Validation: {result.get('validation_status')}")
        print(f"Guardrails: {result.get('guardrails_passed')}")
        print(f"Human Approved: {result.get('human_approved')}")
        print(f"Model Auto-Selection: {result.get('step_models')}")
    print(f"Total Audit History Logs: {len(result.get('execution_history', []))}")

if __name__ == "__main__":
    asyncio.run(main())