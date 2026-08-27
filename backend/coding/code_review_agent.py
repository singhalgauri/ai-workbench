"""
code_review_agent.py
────────────────────
LangGraph node: code_review_node

Two independent security checks on the same diff, in order:

  1. Static analysis  – deterministic regex patterns on added lines only.
                        Cannot be talked out of a finding by a clever prompt.

  2. LLM review pass  – deliberately uses a different model from the coder
                        to avoid shared blind spots.  Only sees the diff and
                        the static findings; never the whole file.

State fields read
─────────────────
  diff              – git diff base_commit..HEAD (full task diff)
  iteration         – current retry count (for audit log)

State fields written
────────────────────
  security_verdict   – "clean" | "suspicious" | "malicious"
  security_findings  – List[str] of human-readable finding strings
  review_passed      – bool  (True only when verdict == "clean")
  review_feedback    – str   guidance for the coder on failure/suspicion
  execution_history  – appended audit entry
"""

import os
import re
import textwrap
from dataclasses import dataclass, field
from typing import Literal

from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage

# ── Model configuration ────────────────────────────────────────────────────────
# Deliberately different from CODING_MODEL so the reviewer doesn't share
# the same training distribution — or the same blind spots — as the author.
REVIEW_MODEL = os.getenv("REVIEW_MODEL", "llama3.1:latest")

Verdict = Literal["clean", "suspicious", "malicious"]


# ── Static analysis ────────────────────────────────────────────────────────────

@dataclass
class StaticRule:
    name: str
    pattern: re.Pattern
    severity: Verdict       # worst-case verdict if this rule fires
    description: str


# Rules are checked only against lines that begin with '+' in the diff
# (i.e. lines that were *added*), ignoring the '+++ b/filename' header lines.
_STATIC_RULES: list[StaticRule] = [
    # Code execution
    StaticRule("eval",            re.compile(r"\beval\s*\("),                   "malicious",   "eval() executes arbitrary code"),
    StaticRule("exec",            re.compile(r"\bexec\s*\("),                   "malicious",   "exec() executes arbitrary code"),
    StaticRule("compile",         re.compile(r"\bcompile\s*\("),                "suspicious",  "compile() can be used to build runtime code objects"),
    # Shell / OS access
    StaticRule("os.system",       re.compile(r"\bos\.system\s*\("),             "malicious",   "os.system() spawns arbitrary shell commands"),
    StaticRule("os.popen",        re.compile(r"\bos\.popen\s*\("),              "malicious",   "os.popen() opens a shell pipe"),
    StaticRule("subprocess",      re.compile(r"\bsubprocess\.(run|call|Popen|check_output)\s*\("), "suspicious", "subprocess invocation — verify no shell=True with user input"),
    StaticRule("shell=True",      re.compile(r"shell\s*=\s*True"),              "malicious",   "shell=True in subprocess is a command-injection vector"),
    # Serialisation
    StaticRule("pickle.loads",    re.compile(r"\bpickle\.loads?\s*\("),         "malicious",   "pickle.loads() can execute arbitrary code on deserialisation"),
    StaticRule("marshal.loads",   re.compile(r"\bmarshal\.loads?\s*\("),        "malicious",   "marshal.loads() is unsafe on untrusted input"),
    StaticRule("yaml.load",       re.compile(r"\byaml\.load\s*\("),             "suspicious",  "yaml.load() without Loader= can execute arbitrary code"),
    # Dynamic imports
    StaticRule("__import__",      re.compile(r"\b__import__\s*\("),             "suspicious",  "__import__() can load arbitrary modules"),
    StaticRule("importlib",       re.compile(r"\bimportlib\.import_module\s*\("), "suspicious","importlib.import_module() — verify the module name is safe"),
    # Filesystem writes
    StaticRule("open-write",      re.compile(r'\bopen\s*\([^)]*["\'][wa]["\']'), "suspicious","File opened in write/append mode — verify path is safe"),
    # Network
    StaticRule("socket",          re.compile(r"\bsocket\.socket\s*\("),         "suspicious",  "Raw socket — check it doesn't violate sandbox network policy"),
    StaticRule("urllib.request",  re.compile(r"\burllib\.request\.(urlopen|urlretrieve)\s*\("), "suspicious", "urllib outbound request"),
    StaticRule("requests.get/post", re.compile(r"\brequests\.(get|post|put|delete|patch)\s*\("), "suspicious", "requests outbound HTTP call"),
    # Obfuscation
    StaticRule("base64-decode",   re.compile(r"\bbase64\.b64decode\s*\("),      "suspicious",  "base64 decode — common obfuscation step"),
    StaticRule("codecs-decode",   re.compile(r"\bcodecs\.decode\s*\("),         "suspicious",  "codecs.decode() — potential obfuscation"),
    # Env / secrets
    StaticRule("hardcoded-secret",re.compile(r'(?:password|secret|token|api_?key)\s*=\s*["\'][^"\']{6,}["\']', re.IGNORECASE), "suspicious", "Possible hardcoded credential"),
]

_VERDICT_RANK: dict[Verdict, int] = {"clean": 0, "suspicious": 1, "malicious": 2}


@dataclass
class StaticFinding:
    rule: str
    severity: Verdict
    line_no: int        # line number in the diff (1-indexed)
    line_text: str
    description: str

    def __str__(self) -> str:
        preview = self.line_text.strip()[:120]
        return f"[{self.severity.upper()}] {self.rule}: {self.description}  (diff line {self.line_no}): {preview}"


def _added_lines(diff: str) -> list[tuple[int, str]]:
    """
    Return (line_number_in_diff, line_text) for every added line
    (starts with '+') excluding the diff header lines ('+++').
    """
    result = []
    for i, line in enumerate(diff.splitlines(), start=1):
        if line.startswith("+") and not line.startswith("+++"):
            result.append((i, line[1:]))   # strip the leading '+'
    return result


def run_static_analysis(diff: str) -> tuple[Verdict, list[StaticFinding]]:
    """
    Scan every added line against _STATIC_RULES.
    Returns the worst verdict found and a list of all findings.
    """
    findings: list[StaticFinding] = []
    worst: Verdict = "clean"

    for line_no, line_text in _added_lines(diff):
        for rule in _STATIC_RULES:
            if rule.pattern.search(line_text):
                findings.append(StaticFinding(
                    rule=rule.name,
                    severity=rule.severity,
                    line_no=line_no,
                    line_text=line_text,
                    description=rule.description,
                ))
                if _VERDICT_RANK[rule.severity] > _VERDICT_RANK[worst]:
                    worst = rule.severity

    return worst, findings


# ── LLM review pass ────────────────────────────────────────────────────────────

_REVIEW_SYSTEM_PROMPT = textwrap.dedent("""
    You are a senior security engineer performing a code review.
    You will be shown a git diff (added lines only) and any static-analysis
    findings already raised by an automated tool.

    Your job:
    1. Confirm, escalate, or dismiss each static finding with a brief rationale.
    2. Look for security issues the static tool missed — logic flaws,
       injection vectors, insecure defaults, data-exposure risks, etc.
    3. Return your verdict in EXACTLY the following format and nothing else:

    VERDICT: <clean|suspicious|malicious>
    FINDINGS:
    - <finding 1>
    - <finding 2>
    FEEDBACK:
    <Concise, actionable guidance for the developer.  If verdict is clean,
    write "No issues found.">

    Rules:
    - Use "malicious" only when the code could cause direct, serious harm.
    - Use "suspicious" for anything that warrants human review before merging.
    - Use "clean" only when you are confident nothing needs attention.
    - Do not hallucinate findings.  If you are unsure, say so.
    - Keep FEEDBACK under 300 words.
""").strip()


def _build_review_message(diff: str, static_findings: list[StaticFinding]) -> str:
    parts: list[str] = []

    if static_findings:
        bullet_list = "\n".join(f"  - {f}" for f in static_findings)
        parts.append(f"## Static-Analysis Findings (already detected)\n{bullet_list}")
    else:
        parts.append("## Static-Analysis Findings\nNone detected by the static tool.")

    # Only show added lines to keep the prompt tight
    added = "\n".join(
        f"{ln:4d}: {txt}"
        for ln, txt in _added_lines(diff)
    ) or "(no added lines in diff)"
    parts.append(f"## Added Lines (diff)\n```diff\n{added}\n```")

    return "\n\n".join(parts)


def _parse_llm_response(text: str) -> tuple[Verdict, list[str], str]:
    """
    Parse the structured LLM output.

    Returns (verdict, findings_list, feedback_text).
    Falls back to ("suspicious", [], raw_text) if parsing fails.
    """
    verdict: Verdict = "suspicious"
    findings: list[str] = []
    feedback = ""

    # Verdict
    v_match = re.search(r"VERDICT\s*:\s*(clean|suspicious|malicious)", text, re.IGNORECASE)
    if v_match:
        verdict = v_match.group(1).lower()  # type: ignore[assignment]

    # Findings block
    f_match = re.search(r"FINDINGS\s*:\s*\n(.*?)(?:FEEDBACK\s*:|$)", text, re.DOTALL | re.IGNORECASE)
    if f_match:
        for line in f_match.group(1).splitlines():
            stripped = line.strip().lstrip("-•*").strip()
            if stripped:
                findings.append(stripped)

    # Feedback block
    fb_match = re.search(r"FEEDBACK\s*:\s*\n?(.*)", text, re.DOTALL | re.IGNORECASE)
    if fb_match:
        feedback = fb_match.group(1).strip()

    if not feedback:
        feedback = text.strip()   # fallback: whole response

    return verdict, findings, feedback


# ── LangGraph node ─────────────────────────────────────────────────────────────

async def code_review_node(state: dict) -> dict:
    """
    LangGraph node function.

    1. Runs static analysis on the diff (fast, deterministic).
    2. Sends diff + static findings to a separate LLM reviewer.
    3. Merges verdicts (worst wins) and writes results into state.
    """
    diff: str = state.get("diff", "")
    iteration: int = state.get("iteration", 1)

    print(f"--> [Code Review] iteration={iteration}  model={REVIEW_MODEL}")

    # ── Guard: nothing to review ───────────────────────────────────────────────
    if not diff.strip():
        print("    |-- no diff available -- skipping review")
        return {
            "security_verdict": "clean",
            "security_findings": [],
            "review_passed": True,
            "review_feedback": "No diff available; review skipped.",
            "execution_history": [
                {"node": "code_review", "status": "skipped", "reason": "no_diff"}
            ],
        }

    # ── 1. Static analysis ─────────────────────────────────────────────────────
    static_verdict, static_findings = run_static_analysis(diff)
    print(f"    |-- static verdict : {static_verdict.upper()}  ({len(static_findings)} finding(s))")

    # ── 2. LLM review pass ─────────────────────────────────────────────────────
    llm = ChatOllama(model=REVIEW_MODEL, temperature=0)
    review_message = _build_review_message(diff, static_findings)

    response = await llm.ainvoke(
        [
            SystemMessage(content=_REVIEW_SYSTEM_PROMPT),
            HumanMessage(content=review_message),
        ]
    )
    llm_verdict, llm_findings, llm_feedback = _parse_llm_response(
        str(response.content)
    )
    print(f"    |-- LLM verdict    : {llm_verdict.upper()}  ({len(llm_findings)} finding(s))")

    # ── 3. Merge: worst verdict wins ───────────────────────────────────────────
    final_verdict: Verdict = (
        llm_verdict
        if _VERDICT_RANK[llm_verdict] >= _VERDICT_RANK[static_verdict]
        else static_verdict
    )

    all_findings: list[str] = [str(f) for f in static_findings] + llm_findings
    review_passed = final_verdict == "clean"
    print(f"    |-- final verdict  : {final_verdict.upper()}  passed={review_passed}")

    # Build feedback for the coder (only meaningful on failure / suspicion)
    if review_passed:
        review_feedback = "No issues found."
    else:
        static_block = (
            "\n".join(f"  * {f}" for f in static_findings)
            if static_findings else "  (none)"
        )
        review_feedback = textwrap.dedent(f"""
            Security review FAILED -- verdict: {final_verdict.upper()}

            Static findings:
            {static_block}

            Reviewer feedback:
            {llm_feedback}

            Address all findings before the next iteration.
        """).strip()

    return {
        "security_verdict": final_verdict,
        "security_findings": all_findings,
        "review_passed": review_passed,
        "review_feedback": review_feedback,
        "execution_history": [
            {
                "node": "code_review",
                "status": "passed" if review_passed else "failed",
                "verdict": final_verdict,
                "static_findings": str(len(static_findings)),
                "llm_findings": str(len(llm_findings)),
                "iteration": str(iteration),
                "model": REVIEW_MODEL,
            }
        ],
    }
