"""
task_store.py
─────────────
In-memory registry for all pipeline runs started via the HTTP server.

Each TaskRecord holds:
  - the current AgentState snapshot
  - a running log of execution_history events
  - status: "queued" | "running" | "awaiting_approval" | "completed" | "failed"
  - a per-task asyncio.Queue for SSE fan-out

Thread/async safety:
  All mutation goes through the TaskStore singleton which acquires a
  per-task asyncio.Lock before writing.  SSE consumers subscribe to an
  asyncio.Queue; producers push events via `push_event()`.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


TaskStatus = str  # "queued" | "running" | "awaiting_approval" | "completed" | "failed"


@dataclass
class TaskRecord:
    task_id: str
    task_name: str              # the user prompt (truncated for display)
    file_path: Optional[str]
    status: TaskStatus = "queued"
    progress: int = 0           # 0-100, estimated by node count
    started_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None

    # Full execution history, each entry is a dict matching AgentState's schema
    history: List[Dict[str, Any]] = field(default_factory=list)

    # Final state snapshot written when the graph finishes
    result: Optional[Dict[str, Any]] = None

    # Set when human_approval fires — server waits on this event
    approval_event: asyncio.Event = field(default_factory=asyncio.Event)
    approval_decision: Optional[str] = None  # "yes" | "no"

    # SSE subscriber queues — one per open browser connection
    _subscribers: List[asyncio.Queue] = field(default_factory=list)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    # ── subscriber management ──────────────────────────────────────────────────

    def subscribe(self) -> asyncio.Queue:
        """Return a new Queue that will receive all future events for this task."""
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        try:
            self._subscribers.remove(q)
        except ValueError:
            pass

    async def push_event(self, event: Dict[str, Any]) -> None:
        """Append to history and fan-out to all open SSE connections."""
        async with self._lock:
            self.history.append(event)
        for q in list(self._subscribers):
            await q.put(event)

    async def close_streams(self) -> None:
        """Signal all SSE streams that the task is done."""
        sentinel = {"type": "done", "status": self.status}
        for q in list(self._subscribers):
            await q.put(sentinel)

    # ── human approval helpers ─────────────────────────────────────────────────

    async def wait_for_approval(self) -> str:
        """Block until the frontend POSTs an approval decision."""
        await self.approval_event.wait()
        return self.approval_decision or "no"

    def set_approval(self, decision: str) -> None:
        self.approval_decision = decision
        self.approval_event.set()

    # ── serialisation (for GET /tasks) ────────────────────────────────────────

    def to_dict(self) -> Dict[str, Any]:
        elapsed = time.time() - self.started_at
        if elapsed < 60:
            started_label = f"{int(elapsed)} sec ago"
        elif elapsed < 3600:
            started_label = f"{int(elapsed // 60)} min ago"
        else:
            started_label = f"{int(elapsed // 3600)} hr ago"

        return {
            "id": self.task_id,
            "name": self.task_name[:60],
            "description": self.file_path or "Direct prompt",
            "status": _ui_status(self.status),
            "progress": self.progress,
            "started": started_label,
            "logs": [
                _format_log(e)
                for e in self.history
                if isinstance(e, dict) and e.get("node")
            ],
        }


def _ui_status(status: TaskStatus) -> str:
    return {
        "queued": "Queued",
        "running": "Running",
        "awaiting_approval": "Running",
        "completed": "Completed",
        "failed": "Completed",
    }.get(status, status.capitalize())


def _format_log(event: Dict[str, Any]) -> str:
    ts = time.strftime("%H:%M:%S")
    node = event.get("node", "?")
    st = event.get("status", "")
    return f"[{ts}] {node}: {st}"


# ── singleton store ────────────────────────────────────────────────────────────

class TaskStore:
    def __init__(self):
        self._tasks: Dict[str, TaskRecord] = {}
        self._lock = asyncio.Lock()

    def create(self, task_name: str, file_path: Optional[str] = None) -> TaskRecord:
        tid = str(uuid.uuid4())
        record = TaskRecord(task_id=tid, task_name=task_name, file_path=file_path)
        self._tasks[tid] = record
        return record

    def get(self, task_id: str) -> Optional[TaskRecord]:
        return self._tasks.get(task_id)

    def all(self) -> List[TaskRecord]:
        return sorted(self._tasks.values(), key=lambda r: r.started_at, reverse=True)


_store: Optional[TaskStore] = None


def get_task_store() -> TaskStore:
    global _store
    if _store is None:
        _store = TaskStore()
    return _store
