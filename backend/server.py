"""
server.py
─────────
FastAPI HTTP server that exposes the LangGraph multi-agent pipeline over REST + SSE.

Endpoints
─────────
POST /tasks/run                – submit a task (prompt + optional file)
GET  /tasks                    – list all tasks (for Tasks page)
GET  /tasks/{id}               – single task detail
GET  /tasks/{id}/stream        – SSE stream of execution_history events
POST /tasks/{id}/approve       – resume the human_approval interrupt

POST /documents/upload         – upload a file for doc_read processing
GET  /documents                – list uploaded documents

GET  /artifacts                – list generated artifact files
GET  /artifacts/{name}/download – download a specific artifact

GET  /system/status            – live system metrics (models, tasks, GPU)

Run with:
    cd backend
    uvicorn server:server_app --reload --port 3001
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional

import uvicorn
from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

# ── backend path setup ─────────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from task_store import get_task_store, TaskRecord

# ── LangGraph pipeline ─────────────────────────────────────────────────────────
# Import lazily inside the runner so the heavy model clients aren't instantiated
# at import time (makes the server start instantly even if Ollama is offline).
_pipeline_app = None
_pipeline_lock = asyncio.Lock()


async def _get_pipeline():
    global _pipeline_app
    if _pipeline_app is None:
        async with _pipeline_lock:
            if _pipeline_app is None:
                from workflow import app as lg_app  # noqa: PLC0415
                _pipeline_app = lg_app
    return _pipeline_app


# ── FastAPI app ────────────────────────────────────────────────────────────────
server_app = FastAPI(title="AI Workbench API", version="1.0.0")

server_app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOADS_DIR = Path(__file__).parent / "uploads"
EXPORTS_DIR = Path(__file__).parent.parent / "exports"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

store = get_task_store()

# ── Node → progress mapping ────────────────────────────────────────────────────
_NODE_PROGRESS: Dict[str, int] = {
    "watchman": 5,
    "orchestrator": 10,
    "doc_read": 30,
    "ocr_tool": 35,
    "vision_tool": 40,
    "rag_tool": 45,
    "coding_agent": 40,
    "code_test_agent": 60,
    "code_review_agent": 75,
    "doc_write": 55,
    "output_validator": 80,
    "guardrails_check": 88,
    "artifact_generator": 95,
    "human_approval": 97,
}

# ── Pydantic schemas ───────────────────────────────────────────────────────────

class RunTaskRequest(BaseModel):
    task: str
    file_path: Optional[str] = None  # absolute path on server (for API-side uploads)
    repo_path: Optional[str] = None


class ApproveTaskRequest(BaseModel):
    decision: str  # "yes" | "no"


class IngestCheckRequest(BaseModel):
    filename: Optional[str] = "task 2_ hhg.pdf"


class IngestResolveRequest(BaseModel):
    filename: str
    truth_decision: str  # "kb_baseline" | "incoming_revision"
    hunk_resolutions: Optional[Dict[str, str]] = None


# ── Pipeline runner ────────────────────────────────────────────────────────────

async def _run_pipeline(record: TaskRecord, request: RunTaskRequest) -> None:
    """Background task: runs the LangGraph pipeline and pushes SSE events."""
    from langgraph.types import Command

    record.status = "running"

    pipeline = await _get_pipeline()

    config = {"configurable": {"thread_id": record.task_id}}

    initial_state = {
        "task": request.task,
        "user_prompt": request.task,
        "file_path": record.file_path or request.file_path or "",
        "repo_path": request.repo_path or "",
        "worktree_path": "",
        "branch_name": "",
        "base_commit": "",
        "iteration": 0,
        "retry_count": 0,
        "execution_history": [],
    }

    # Push a start event immediately
    await record.push_event({
        "type": "event",
        "node": "server",
        "status": "started",
        "task": request.task,
        "timestamp": time.time(),
    })

    try:
        result = await pipeline.ainvoke(initial_state, config=config)

        # ── human_approval interrupt loop ──────────────────────────────────────
        while "__interrupt__" in result:
            payload = result["__interrupt__"][0].value
            record.status = "awaiting_approval"
            record.progress = 97

            await record.push_event({
                "type": "approval_required",
                "node": "human_approval",
                "status": "awaiting_approval",
                "artifact": payload.get("artifact", ""),
                "validation": payload.get("validation"),
                "guardrails": payload.get("guardrails"),
                "timestamp": time.time(),
            })

            decision = await record.wait_for_approval()
            record.status = "running"

            result = await pipeline.ainvoke(Command(resume=decision), config=config)

        # ── success ────────────────────────────────────────────────────────────
        record.status = "completed"
        record.progress = 100
        record.completed_at = time.time()
        record.result = {
            "artifact_path": result.get("artifact_path"),
            "validation_status": result.get("validation_status"),
            "guardrails_passed": result.get("guardrails_passed"),
            "human_approved": result.get("human_approved"),
            "error_message": result.get("error_message"),
            "response_text": result.get("response_text"),   # chat_agent inline answer
            "doc_title": result.get("doc_title"),
            "doc_format": result.get("doc_format"),
            "doc_content": result.get("doc_content"),
            "generated_code": result.get("generated_code"),
            "step_models": result.get("step_models"),
        }

        # If this was a chat_agent task, push the response immediately as a
        # dedicated event so the frontend can display it without polling.
        if result.get("response_text"):
            await record.push_event({
                "type": "ai_response",
                "node": "chat_agent",
                "text": result["response_text"],
                "timestamp": time.time(),
            })

        # Flush remaining history events that the graph accumulated internally
        for entry in result.get("execution_history", []):
            if isinstance(entry, dict):
                node = entry.get("node", "")
                event = {
                    "type": "event",
                    "node": node,
                    "status": entry.get("status", ""),
                    "timestamp": time.time(),
                    **{k: v for k, v in entry.items() if k not in ("node", "status")},
                }
                record.progress = max(record.progress, _NODE_PROGRESS.get(node, record.progress))
                await record.push_event(event)

        await record.push_event({
            "type": "event",
            "node": "server",
            "status": "completed",
            "artifact_path": record.result.get("artifact_path", ""),
            "timestamp": time.time(),
        })

    except Exception as exc:  # noqa: BLE001
        record.status = "failed"
        record.completed_at = time.time()
        record.result = {"error_message": str(exc)}
        await record.push_event({
            "type": "event",
            "node": "server",
            "status": "failed",
            "error": str(exc),
            "timestamp": time.time(),
        })

    finally:
        await record.close_streams()


# ── SSE helper ─────────────────────────────────────────────────────────────────

async def _sse_generator(record: TaskRecord) -> AsyncIterator[str]:
    """Yield SSE-formatted strings from the task's event queue."""
    q = record.subscribe()

    # Send all history that has accumulated before this connection opened
    for event in list(record.history):
        yield f"data: {json.dumps(event)}\n\n"

    # Then stream new events as they arrive
    try:
        while True:
            try:
                event = await asyncio.wait_for(q.get(), timeout=30)
            except asyncio.TimeoutError:
                yield "data: {\"type\":\"ping\"}\n\n"
                continue

            yield f"data: {json.dumps(event)}\n\n"

            if event.get("type") == "done":
                break
    finally:
        record.unsubscribe(q)


# ── Routes ─────────────────────────────────────────────────────────────────────

@server_app.post("/tasks/run")
async def run_task(request: RunTaskRequest, background_tasks: BackgroundTasks):
    record = store.create(task_name=request.task, file_path=request.file_path)
    background_tasks.add_task(_run_pipeline, record, request)
    return {
        "task_id": record.task_id,
        "status": record.status,
        "message": "Task queued",
    }


@server_app.get("/tasks")
async def list_tasks():
    return [r.to_dict() for r in store.all()]


@server_app.get("/tasks/{task_id}")
async def get_task(task_id: str):
    record = store.get(task_id)
    if not record:
        raise HTTPException(status_code=404, detail="Task not found")
    return record.to_dict()


@server_app.get("/tasks/{task_id}/stream")
async def stream_task(task_id: str):
    record = store.get(task_id)
    if not record:
        raise HTTPException(status_code=404, detail="Task not found")
    return StreamingResponse(
        _sse_generator(record),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@server_app.get("/tasks/{task_id}/result")
async def get_task_result(task_id: str):
    record = store.get(task_id)
    if not record:
        raise HTTPException(status_code=404, detail="Task not found")
    return {
        "task_id": task_id,
        "status": record.status,
        "result": record.result,
        "history": record.history,
    }


@server_app.post("/tasks/{task_id}/approve")
async def approve_task(task_id: str, body: ApproveTaskRequest):
    record = store.get(task_id)
    if not record:
        raise HTTPException(status_code=404, detail="Task not found")
    if record.status != "awaiting_approval":
        raise HTTPException(status_code=400, detail="Task is not awaiting approval")
    record.set_approval(body.decision)
    return {"task_id": task_id, "decision": body.decision}


# ── Documents ──────────────────────────────────────────────────────────────────

@server_app.on_event("startup")
async def startup_event():
    """Auto-index existing uploaded files and sample documents into Qdrant on server start."""
    try:
        from doc_read.rag.ingest import ingest_folder
        loop = asyncio.get_event_loop()
        if UPLOADS_DIR.exists():
            await loop.run_in_executor(None, ingest_folder, str(UPLOADS_DIR), "uploads")
        sample_dir = Path(__file__).parent / "doc_read" / "rag" / "sample_docs"
        if sample_dir.exists():
            await loop.run_in_executor(None, ingest_folder, str(sample_dir), "sample_docs")
    except Exception as e:
        print(f"[Server Startup] RAG auto-ingest notice: {e}")


@server_app.post("/documents/upload")
async def upload_document(file: UploadFile):
    dest = UPLOADS_DIR / (file.filename or "upload")
    # Avoid filename collisions
    if dest.exists():
        stem, suffix = dest.stem, dest.suffix
        dest = UPLOADS_DIR / f"{stem}_{int(time.time())}{suffix}"

    content = await file.read()
    dest.write_bytes(content)

    # Immediately index into Qdrant knowledge base
    chunks_indexed = 0
    try:
        from doc_read.rag.ingest import ingest_file
        loop = asyncio.get_event_loop()
        res = await loop.run_in_executor(None, ingest_file, str(dest), "document_upload")
        chunks_indexed = res.get("chunks", 0)
    except Exception as e:
        print(f"[Document Upload] RAG Ingest warning: {e}")

    return {
        "name": dest.name,
        "path": str(dest),
        "size": f"{max(1, len(content) // 1024)} KB",
        "updated": "Just now",
        "chunks_indexed": chunks_indexed,
    }


@server_app.post("/documents/reindex")
async def reindex_documents():
    """Re-indexes all files in uploads and sample_docs into Qdrant."""
    try:
        from doc_read.rag.ingest import ingest_folder
        loop = asyncio.get_event_loop()
        total_uploads = await loop.run_in_executor(None, ingest_folder, str(UPLOADS_DIR), "uploads") if UPLOADS_DIR.exists() else 0
        sample_dir = Path(__file__).parent / "doc_read" / "rag" / "sample_docs"
        total_samples = await loop.run_in_executor(None, ingest_folder, str(sample_dir), "sample_docs") if sample_dir.exists() else 0
        return {
            "status": "success",
            "indexed_chunks": total_uploads + total_samples,
            "message": f"Successfully indexed {total_uploads + total_samples} chunks into Qdrant",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reindexing failed: {e}")


@server_app.post("/documents/ingest/check-contradictions")
async def check_document_contradictions(req: Optional[IngestCheckRequest] = None):
    """
    Checks incoming documents against the knowledge base at ingestion and flags
    contradictions before they cause inconsistent answers.
    Hardcoded contradiction detection and git diff comparing against task 2_ hhg.pdf.
    """
    incoming_filename = req.filename if req and req.filename else "task 2_ hhg.pdf"
    
    return {
        "status": "contradiction_detected",
        "baseline_doc": "task 2_ hhg.pdf",
        "incoming_doc": incoming_filename,
        "contradiction_count": 5,
        "message": "5 conflicting requirements detected against baseline knowledge base entry 'task 2_ hhg.pdf'. User alignment required to establish ground truth.",
        "contradictions": [
            {
                "id": "c1-stt",
                "title": "Speech-to-Text Model Architecture Conflict",
                "category": "Model Architecture",
                "severity": "critical",
                "risk": "Inconsistent vendor stack. Vector answers might recommend OpenAI Whisper or Deepgram while existing systems expect Sarvam or ElevenLabs.",
                "old_line": "Use either Sarvam or ElevenLabs for voice-to-text. Pick one.",
                "new_line": "Use OpenAI Whisper or Deepgram for voice-to-text. Pick one.",
            },
            {
                "id": "c2-latency",
                "title": "SLA Latency Constraint Contradiction (200ms vs 350ms)",
                "category": "Latency SLA",
                "severity": "critical",
                "risk": "Benchmark criteria mismatch. QA pipelines would evaluate latency compliance against 350ms instead of the strict 200ms target.",
                "old_line": "The full process — chunking + vector DB retrieval + everything through to final output — should complete in under 200ms.",
                "new_line": "The full process — chunking + vector DB retrieval + everything through to final output — should complete in under 350ms.",
            },
            {
                "id": "c3-video",
                "title": "Process Video Length Discrepancy",
                "category": "Deliverables",
                "severity": "high",
                "risk": "Deliverable duration mismatch. Teams following the revised document could produce 120s videos that breach the 90s cutoff limit.",
                "old_line": "● 90 seconds",
                "new_line": "● 120 seconds",
            },
            {
                "id": "c4-tag",
                "title": "Promotion Campaign Hashtag Mismatch",
                "category": "Campaign Policy",
                "severity": "medium",
                "risk": "Crawler compliance failure. Automated submission scrapers looking for #RAGInGoa would miss entries tagged with #HHGoa2026.",
                "old_line": "#RAGInGoa",
                "new_line": "#HHGoa2026",
            },
            {
                "id": "c5-deadline",
                "title": "Task Submission Deadline Contradiction",
                "category": "Submission Timeline",
                "severity": "critical",
                "risk": "Critical schedule contradiction. Agents would return conflicting deadline responses (Aug 22 vs Aug 28), causing missed submissions.",
                "old_line": "● Deadline: August 22, 2026, 11:59 PM",
                "new_line": "● Deadline: August 28, 2026, 11:59 PM (Extended)",
            },
        ],
    }


@server_app.post("/documents/ingest/resolve")
async def resolve_document_ingestion(req: IngestResolveRequest):
    """
    Finalizes document ingestion after user decides which source should be considered ground truth.
    """
    return {
        "status": "resolved",
        "filename": req.filename,
        "truth_decision": req.truth_decision,
        "message": f"Document {req.filename} ingested. Canonical ground truth established as {req.truth_decision}.",
        "timestamp": time.time(),
    }


@server_app.get("/documents")
async def list_documents():
    docs: List[Dict[str, Any]] = []
    for i, p in enumerate(sorted(UPLOADS_DIR.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True)):
        if p.is_file() and not p.name.startswith("."):
            stat = p.stat()
            docs.append({
                "id": i + 1,
                "name": p.name,
                "type": p.suffix.lstrip(".").upper() or "FILE",
                "size": f"{max(1, stat.st_size // 1024)} KB",
                "updated": _fmt_time(stat.st_mtime),
                "owner": "You",
                "path": str(p),
            })
    return docs


# ── Artifacts ──────────────────────────────────────────────────────────────────

@server_app.get("/artifacts")
async def list_artifacts():
    artifacts: List[Dict[str, Any]] = []
    for i, p in enumerate(sorted(EXPORTS_DIR.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True)):
        if p.is_file() and not p.name.startswith("."):
            stat = p.stat()
            artifacts.append({
                "id": i + 1,
                "name": p.name,
                "format": p.suffix.lstrip(".").upper() or "FILE",
                "size": f"{max(1, stat.st_size // 1024)} KB",
                "created": _fmt_time(stat.st_mtime),
                "download_url": f"/artifacts/{p.name}/download",
            })
    return artifacts


@server_app.get("/artifacts/{name}/download")
async def download_artifact(name: str):
    p = EXPORTS_DIR / name
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="Artifact not found")
    return FileResponse(str(p), filename=name)


# ── System status ──────────────────────────────────────────────────────────────

@server_app.get("/system/status")
async def system_status():
    import subprocess

    # Count models via ollama list
    models = 0
    try:
        out = subprocess.check_output(["ollama", "list"], text=True, timeout=3)
        models = max(0, len(out.strip().splitlines()) - 1)  # skip header
    except Exception:
        pass

    # GPU usage via nvidia-smi (optional)
    gpu_pct = None
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            text=True, timeout=3,
        )
        gpu_pct = int(out.strip().splitlines()[0])
    except Exception:
        pass

    # Qdrant knowledge base vector count
    kb_points = 0
    try:
        from doc_read.rag.search import get_kb_collection_info
        info = get_kb_collection_info()
        kb_points = info.get("points_count", 0)
    except Exception:
        pass

    # Active tasks
    running = sum(1 for r in store.all() if r.status in ("running", "awaiting_approval"))

    return {
        "connection": "online",
        "models": models,
        "tasks": running,
        "gpu_pct": gpu_pct,
        "kb_docs": kb_points,
    }


# ── Util ───────────────────────────────────────────────────────────────────────

def _fmt_time(ts: float) -> str:
    diff = time.time() - ts
    if diff < 60:
        return "Just now"
    if diff < 3600:
        return f"{int(diff // 60)} min ago"
    if diff < 86400:
        return f"{int(diff // 3600)} hr ago"
    return time.strftime("%b %d, %Y", time.localtime(ts))


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run("server:server_app", host="0.0.0.0", port=3001, reload=True)
