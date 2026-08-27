"""
coding_agent.py
───────────────
LangGraph node: coding_agent

Responsibilities
────────────────
1. Build a prompt from:
     - state["task"]           → original human request (immutable)
     - state["extracted_text"] → doc-read context (optional)
     - state["retrieved_context"] → RAG context (optional)
     - state["review_feedback"]   → reviewer/sandbox feedback on retry (optional)
     - state["diff"]              → running diff so the LLM sees what already changed (optional)

2. Call the configured LLM (CODING_MODEL env var, default qwen2.5-coder:7b).

3. Parse the response → extract a filename + code block.

4. Write the file directly into state["worktree_path"] — a real git checkout,
   so imports, config lookups, and .gitignore all behave as in production.

5. Stage all changes and commit.  Every iteration gets its own commit, even
   ones that go on to fail testing.

6. Recompute git diff base_commit..HEAD so downstream nodes always see the
   full picture of what changed.

7. Bump state["iteration"] and return updated state fields.

Return dict keys written
────────────────────────
  generated_code   – raw code string handed to the test node
  diff             – updated git diff base_commit..HEAD
  iteration        – incremented counter
  execution_history – appended audit entry
"""

import os
import re
import subprocess
import textwrap
from pathlib import Path
from typing import Optional

from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage

# ── Model configuration ────────────────────────────────────────────────────────
CODING_MODEL = os.getenv("CODING_MODEL", "qwen2.5-coder:7b")

# ── System prompt ──────────────────────────────────────────────────────────────
SYSTEM_PROMPT = textwrap.dedent("""
    You are an expert software engineer working inside a real git repository.

    Your job:
    1. Read the task description and any provided context carefully.
    2. Write clean, correct, production-quality Python code that fulfils the task.
    3. If feedback from a previous attempt is provided, address every point raised.
    4. If a running diff is provided, treat it as context for what has already been done.

    Output format (STRICT — no prose outside the fenced block):
    ```python
    # FILENAME: relative/path/to/file.py
    <full file content here>
    ```

    Rules:
    - Output exactly ONE fenced python block.
    - The first line inside the block MUST be a `# FILENAME:` comment.
    - Use relative paths from the repo root (e.g. `src/utils/math.py`).
    - Write the complete file — never use placeholders or ellipsis.
    - Do not add explanatory text before or after the block.
""").strip()


# ── Git helpers ────────────────────────────────────────────────────────────────

def _git(args: list[str], cwd: str) -> str:
    """Run a git command inside *cwd* and return stdout. Raises on non-zero exit."""
    result = subprocess.run(
        ["git"] + args,
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed:\n{result.stderr.strip()}"
        )
    return result.stdout.strip()


def _stage_and_commit(worktree: str, iteration: int, task_summary: str) -> str:
    """Stage everything and create a commit. Returns the new HEAD SHA."""
    _git(["add", "-A"], cwd=worktree)
    # If nothing changed (idempotent run), git commit would fail — allow that.
    try:
        _git(
            ["commit", "-m", f"[agent] iteration {iteration}: {task_summary[:72]}"],
            cwd=worktree,
        )
    except RuntimeError as exc:
        if "nothing to commit" in str(exc).lower():
            pass  # no-op — already committed
        else:
            raise
    return _git(["rev-parse", "HEAD"], cwd=worktree)


def _get_diff(worktree: str, base_commit: str) -> str:
    """Return the full diff from *base_commit* to current HEAD."""
    try:
        return _git(["diff", f"{base_commit}..HEAD"], cwd=worktree)
    except RuntimeError:
        return ""


# ── LLM response parser ────────────────────────────────────────────────────────

def _parse_response(response_text: str) -> tuple[str, str]:
    """
    Extract (filename, code) from the LLM output.

    Expected format:
        ```python
        # FILENAME: path/to/file.py
        <code>
        ```

    Falls back to writing `generated_solution.py` at the worktree root if the
    FILENAME comment is missing.
    """
    # Pull the first fenced block
    fence_match = re.search(
        r"```(?:python)?\s*\n(.*?)```", response_text, re.DOTALL
    )
    if not fence_match:
        # Whole response treated as raw code
        code = response_text.strip()
        return "generated_solution.py", code

    block = fence_match.group(1)

    # Extract FILENAME comment
    filename_match = re.match(r"#\s*FILENAME:\s*(.+)", block.split("\n")[0].strip())
    if filename_match:
        filename = filename_match.group(1).strip()
        # Remove the FILENAME line from the code body
        code_lines = block.split("\n")[1:]
    else:
        filename = "generated_solution.py"
        code_lines = block.split("\n")

    code = "\n".join(code_lines).strip()
    return filename, code


# ── Prompt builder ─────────────────────────────────────────────────────────────

def _build_user_message(state: dict) -> str:
    parts: list[str] = []

    task = state.get("task") or state.get("user_prompt", "")
    parts.append(f"## Task\n{task}")

    if ctx := state.get("extracted_text"):
        parts.append(f"## Document Context\n{ctx}")

    if rag := state.get("retrieved_context"):
        parts.append(f"## Knowledge-Base Context\n{rag}")

    if diff := state.get("diff"):
        parts.append(f"## Work Done So Far (git diff)\n```diff\n{diff}\n```")

    iteration = state.get("iteration", 0)
    if iteration > 0 and (feedback := state.get("review_feedback")):
        parts.append(
            f"## Retry #{iteration} — Reviewer / Sandbox Feedback\n{feedback}\n\n"
            "Address every point raised before producing new code."
        )

    return "\n\n".join(parts)


# ── LangGraph node ─────────────────────────────────────────────────────────────

async def coding_agent_node(state: dict) -> dict:
    """
    LangGraph node function.  Signature matches AgentState (TypedDict).
    """
    worktree: Optional[str] = state.get("worktree_path")
    base_commit: Optional[str] = state.get("base_commit")
    iteration: int = state.get("iteration", 0)
    model_name: str = (
        state.get("step_models", {}).get("coding_agent", CODING_MODEL)
        if state.get("step_models")
        else CODING_MODEL
    )

    print(
        f"--> [Coding Agent] iteration={iteration+1}  model={model_name}"
        + ("  (retry)" if iteration > 0 else "")
    )

    # ── 1. Build and send prompt ───────────────────────────────────────────────
    llm = ChatOllama(model=model_name, temperature=0.2)
    user_message = _build_user_message(state)

    response = await llm.ainvoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_message),
        ]
    )
    raw_output: str = str(response.content).strip()

    # ── 2. Parse filename + code ───────────────────────────────────────────────
    parsed_filename, code = _parse_response(raw_output)
    if state.get("file_path"):
        clean_file = str(state["file_path"]).lstrip("/\\")
        filename = clean_file if clean_file else parsed_filename
    else:
        filename = parsed_filename
    print(f"    |-- writing -> {filename}")

    # ── 3. Write into the worktree (real checkout) ─────────────────────────────
    updates: dict = {}

    if worktree:
        target = Path(worktree) / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code, encoding="utf-8")

        # ── 4. Stage & commit every iteration ─────────────────────────────────
        task_summary = (state.get("task") or state.get("user_prompt", "task"))[:80]
        try:
            _stage_and_commit(worktree, iteration + 1, task_summary)
            print(f"    |-- committed iteration {iteration+1}")
        except RuntimeError as exc:
            print(f"    |-- commit warning: {exc}")

        # ── 5. Refresh the diff ────────────────────────────────────────────────
        if base_commit:
            new_diff = _get_diff(worktree, base_commit)
            updates["diff"] = new_diff
    else:
        # No worktree configured — operate in memory only (dev/test mode)
        print("    |-- [warning] worktree_path not set; code not persisted to disk")

    # ── 6. Return updated state ────────────────────────────────────────────────
    updates.update(
        {
            "generated_code": code,
            "iteration": iteration + 1,
            "execution_history": [
                {
                    "node": "coding_agent",
                    "status": "code_generated",
                    "model": model_name,
                    "iteration": str(iteration + 1),
                    "filename": filename,
                }
            ],
        }
    )
    return updates
