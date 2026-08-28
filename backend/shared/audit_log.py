import hashlib
import json
import time
from typing import Dict, Any, Optional

class AuditLogger:
    def __init__(self, component: str = "general"):
        self.component = component
        self._entries = []

    def log(self, task_id: str, action: str, data: Dict[str, Any]) -> str:
        timestamp = time.time()
        payload_str = json.dumps(data, sort_keys=True, default=str)
        entry_hash = hashlib.sha256(f"{task_id}:{self.component}:{action}:{timestamp}:{payload_str}".encode()).hexdigest()
        entry = {
            "task_id": task_id,
            "component": self.component,
            "action": action,
            "timestamp": timestamp,
            "data": data,
            "hash": entry_hash,
        }
        self._entries.append(entry)
        return entry_hash
