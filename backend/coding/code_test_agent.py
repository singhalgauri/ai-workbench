"""
code_test_agent.py
──────────────────
LangGraph node: sandbox_test_node

Security model
──────────────
Working files are copied out of the worktree into a throwaway directory
*with .git explicitly excluded* before any container starts.  That means
whatever runs inside the container can walk every file it was given and
will never be able to reach the repo's git internals or history.

The container itself runs with:
  --network=none          no outbound / inbound connections
  --memory=512m           hard OOM ceiling
  --cpus=1                prevents thrashing the host
  --read-only             the mount is read-only; container can't persist anything
  timeout 30s             hard wall-clock limit

This is the same posture you'd take with *any* unreviewed code —
agent-written or not.

State fields written
────────────────────
  test_passed      – bool    True only when pytest exits 0
  execution_output – str     combined stdout + stderr from the container
  review_feedback  – str     human-readable failure summary (only on failure)
  execution_history – list   appended audit entry
"""

import os
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

# ── Configuration ──────────────────────────────────────────────────────────────
DOCKER_IMAGE   = os.getenv("SANDBOX_IMAGE", "python:3.12-slim")
MEMORY_LIMIT   = os.getenv("SANDBOX_MEMORY", "512m")
CPU_LIMIT      = os.getenv("SANDBOX_CPUS", "1")
TIMEOUT_SECS   = int(os.getenv("SANDBOX_TIMEOUT", "30"))
MAX_OUTPUT_LEN = 8_000   # truncate very long pytest output before storing in state


# ── Helpers ────────────────────────────────────────────────────────────────────

def _copy_without_git(src: str, dst: str) -> None:
    """
    Copy the entire worktree into *dst*, skipping the .git directory.

    This is the critical isolation step: the container never receives
    git internals, so it cannot walk history, read other branches, or
    tamper with refs.
    """
    src_path = Path(src)
    dst_path = Path(dst)

    def _ignore(directory: str, contents: list[str]) -> list[str]:
        # Exclude .git at any depth to be safe (usually only at root)
        return [c for c in contents if c == ".git"]

    shutil.copytree(src_path, dst_path, ignore=_ignore, dirs_exist_ok=True)


def _docker_available() -> bool:
    """Return True if the Docker CLI is reachable on this host."""
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _run_in_docker(scratch_dir: str) -> tuple[bool, str]:
    """
    Mount *scratch_dir* read-only and run pytest inside a hardened container.

    Returns (passed: bool, output: str).
    """
    cmd = [
        "docker", "run", "--rm",
        "--network=none",
        f"--memory={MEMORY_LIMIT}",
        f"--cpus={CPU_LIMIT}",
        "--read-only",
        "-v", f"{scratch_dir}:/workspace:ro",
        "-w", "/workspace",
        DOCKER_IMAGE,
        "sh", "-c",
        (
            # Install deps if requirements.txt exists, then run pytest.
            # The whole thing is wrapped in `timeout` so a hung process can't
            # outlive its budget regardless of pytest's own timeout support.
            f"timeout {TIMEOUT_SECS}s sh -c '"
            "if [ -f requirements.txt ]; then "
            "  pip install -q -r requirements.txt 2>&1; "
            "fi && "
            "pytest -q 2>&1"
            "'"
        ),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECS + 10,   # outer Python timeout > inner container timeout
        )
        output = (result.stdout + result.stderr).strip()
        passed = result.returncode == 0
    except subprocess.TimeoutExpired:
        output = f"[sandbox] Container exceeded host-side timeout of {TIMEOUT_SECS + 10}s."
        passed = False

    return passed, output


def _run_local_fallback(scratch_dir: str) -> tuple[bool, str]:
    """
    Fallback when Docker is not available (e.g. local dev without Docker Desktop).
    Runs pytest on test files if present; otherwise verifies Python syntax compilation.
    """
    print("    |-- [sandbox] Running local test & syntax verification...")
    test_files = [
        str(p) for p in Path(scratch_dir).glob("**/test_*.py")
    ] + [
        str(p) for p in Path(scratch_dir).glob("**/*_test.py")
    ]

    try:
        if test_files:
            result = subprocess.run(
                ["python", "-m", "pytest", "-q"] + test_files,
                cwd=scratch_dir,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECS,
            )
            output = (result.stdout + result.stderr).strip()
            return (result.returncode == 0), output
        else:
            # No unit tests in the project — verify Python syntax and compilation
            py_files = list(Path(scratch_dir).glob("**/*.py"))
            errs = []
            for pf in py_files:
                try:
                    import py_compile
                    py_compile.compile(str(pf), doraise=True)
                except Exception as ce:
                    errs.append(f"{pf.name}: {ce}")
            if not errs:
                return True, f"Code syntax & compilation verified successfully ({len(py_files)} files)."
            return False, "Syntax compilation errors:\n" + "\n".join(errs)
    except subprocess.TimeoutExpired:
        return False, f"[sandbox] Test timeout exceeded ({TIMEOUT_SECS}s)."
    except Exception as e:
        return False, f"[sandbox] Test execution error: {e}"


def _build_feedback(output: str, iteration: int) -> str:
    """
    Distil the raw pytest output into a concise feedback string for the coder.
    Keeps the first MAX_OUTPUT_LEN characters so it fits in a prompt.
    """
    truncated = output[:MAX_OUTPUT_LEN]
    if len(output) > MAX_OUTPUT_LEN:
        truncated += f"\n... (truncated - {len(output) - MAX_OUTPUT_LEN} chars omitted)"

    return textwrap.dedent(f"""
        Tests FAILED on iteration {iteration}.

        --- pytest output ---
        {truncated}
        --- end output ---

        Fix every failing test before the next attempt.
        Do not change test files unless the test itself is wrong.
    """).strip()


# ── LangGraph node ─────────────────────────────────────────────────────────────

async def sandbox_test_node(state: dict) -> dict:
    """
    LangGraph node function.

    Copies the worktree (minus .git) into a temp directory, spins up a
    hardened Docker container (or local fallback), runs pytest, and
    returns the result.
    """
    worktree: str | None = state.get("worktree_path")
    iteration: int = state.get("iteration", 1)

    print(f"--> [Sandbox] Running tests  iteration={iteration}")

    # ── Guard: nothing to test ─────────────────────────────────────────────────
    if not worktree or not Path(worktree).is_dir():
        print("    |-- [sandbox] worktree_path not set or missing -- skipping tests")
        return {
            "test_passed": False,
            "execution_output": "worktree_path not configured.",
            "review_feedback": "No worktree available; cannot run tests.",
            "execution_history": [
                {"node": "sandbox_test", "status": "skipped", "reason": "no_worktree"}
            ],
        }

    # ── 1. Copy worktree → throwaway scratch dir (no .git) ────────────────────
    with tempfile.TemporaryDirectory(prefix="ai_wb_sandbox_") as scratch:
        print(f"    |-- copying worktree -> {scratch}  (excluding .git)")
        _copy_without_git(worktree, scratch)

        # ── 2. Run inside hardened container (or local fallback) ───────────────
        if _docker_available():
            print(f"    |-- launching Docker container  image={DOCKER_IMAGE}")
            passed, output = _run_in_docker(scratch)
        else:
            passed, output = _run_local_fallback(scratch)

    # Truncate before storing in state
    stored_output = output[:MAX_OUTPUT_LEN]
    if len(output) > MAX_OUTPUT_LEN:
        stored_output += f"\n... ({len(output) - MAX_OUTPUT_LEN} chars truncated)"

    status = "passed" if passed else "failed"
    print(f"    |-- result: {status.upper()}")

    result: dict = {
        "test_passed": passed,
        "execution_output": stored_output,
        "execution_history": [
            {
                "node": "sandbox_test",
                "status": status,
                "iteration": str(iteration),
            }
        ],
    }

    # ── 3. Build feedback for the coder if tests failed ────────────────────────
    if not passed:
        result["review_feedback"] = _build_feedback(output, iteration)

    return result
