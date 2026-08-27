"""
output_validator.py
───────────────────
LangGraph node: output_validator

Responsibilities:
1. Purely DETERMINISTIC (Non-LLM) quality gate.
2. Evaluates schema completeness, required fields, and structural integrity.
3. Scans for forbidden placeholders (e.g. [TODO], [Insert X], Lorem ipsum).
4. Validates table row/column alignment and markdown syntax.
5. Checks word counts and slide counts against minimum quality thresholds.
6. Returns validation_status ("passed" | "failed") and validation_findings.
"""

import re
from typing import Dict, List, Any, Optional
from state import AgentState

# Prohibited placeholder patterns that indicate incomplete generations
PLACEHOLDER_PATTERNS = [
    r"\[(?:insert|todo|tbd|placeholder|your\s+name|company\s+name|date|x+)\]",
    r"\b(?:TODO|TBD|FIXME|XXX)\b",
    r"\bLorem\s+ipsum\b",
    r"<insert[_\s].*?>",
]

def validate_deliverable_deterministic(state: AgentState) -> tuple[bool, List[str]]:
    """
    Runs deterministic verification checks without using an LLM.
    Returns (is_passed, list_of_findings).
    """
    findings: List[str] = []
    is_coding = bool(state.get("generated_code"))
    
    # ── 1. Coding Task Validation ──
    if is_coding:
        code = state.get("generated_code", "").strip()
        if not code:
            findings.append("CRITICAL: Generated code is completely empty.")
            return False, findings
        
        if len(code) < 20:
            findings.append(f"CRITICAL: Generated code is too short ({len(code)} chars).")
            return False, findings
        
        # Check python syntax
        try:
            compile(code, "<sandbox_check>", "exec")
            findings.append("Syntax Check: Python syntax compiled successfully.")
        except SyntaxError as e:
            findings.append(f"CRITICAL: Syntax error in generated code: {e}")
            return False, findings

        return True, findings

    # ── 2. Document & Presentation Deliverable Validation ──
    doc_title = state.get("doc_title", "").strip()
    doc_content = state.get("doc_content", "").strip()
    doc_sections = state.get("doc_sections", [])
    doc_format = (state.get("doc_format") or "md").lower()

    # Check title
    if not doc_title:
        findings.append("CRITICAL: Missing document title.")
    elif len(doc_title) < 3:
        findings.append("WARNING: Document title is unusually short (< 3 characters).")
    else:
        findings.append(f"Schema Check: Document title present ('{doc_title[:40]}...').")

    # Check content / sections presence
    if not doc_content and not doc_sections:
        findings.append("CRITICAL: Both doc_content and doc_sections are empty.")
        return False, findings

    # Section counts
    if not isinstance(doc_sections, list) or len(doc_sections) == 0:
        findings.append("WARNING: Structured doc_sections list is empty; relying on raw markdown.")
    else:
        findings.append(f"Structure Check: Found {len(doc_sections)} structured sections/slides.")
        
        if doc_format == "pptx" and len(doc_sections) < 2:
            findings.append("WARNING: Presentation contains fewer than 2 slides.")

        # Inspect individual section completeness
        for idx, sec in enumerate(doc_sections, 1):
            heading = str(sec.get("heading", "")).strip()
            content = str(sec.get("content", "")).strip()
            bullets = sec.get("bullet_points", [])
            table = sec.get("table")

            if not heading:
                findings.append(f"Section #{idx}: Missing section heading.")
            if not content and not bullets and not table:
                findings.append(f"Section #{idx} ('{heading}'): Has no content, bullets, or table.")

            # Validate table if present
            if table and isinstance(table, dict):
                headers = table.get("headers", [])
                rows = table.get("rows", [])
                if headers and rows:
                    expected_cols = len(headers)
                    for r_idx, row in enumerate(rows, 1):
                        if len(row) != expected_cols:
                            findings.append(
                                f"Section #{idx} Table Row {r_idx}: Column mismatch (expected {expected_cols}, got {len(row)})."
                            )

    # Word count thresholds
    parts = []
    if doc_content:
        parts.append(doc_content)
    if doc_sections:
        for s in doc_sections:
            parts.append(str(s.get("heading", "")))
            parts.append(str(s.get("content", "")))
            parts.extend(s.get("bullet_points", []))
            if s.get("table") and isinstance(s.get("table"), dict):
                for row in s.get("table", {}).get("rows", []):
                    parts.extend([str(c) for c in row])
    
    total_text = " ".join(parts).strip()
    word_count = len(total_text.split())
    if word_count < 25:
        findings.append(f"CRITICAL: Deliverable is too brief ({word_count} words; minimum is 25).")
    else:
        findings.append(f"Completeness Check: Word count verified ({word_count} words).")

    # Unfinished placeholder check
    for pattern in PLACEHOLDER_PATTERNS:
        matches = re.findall(pattern, total_text, re.IGNORECASE)
        if matches:
            findings.append(f"CRITICAL: Found uncompleted placeholder patterns: {list(set(matches))[:3]}")

    # Markdown code fence balancing check
    fence_count = total_text.count("```")
    if fence_count % 2 != 0:
        findings.append("WARNING: Markdown contains an unclosed code fence (```).")

    critical_failures = [f for f in findings if f.startswith("CRITICAL:")]
    is_passed = (len(critical_failures) == 0)

    return is_passed, findings


async def output_validator_node(state: AgentState) -> dict:
    """LangGraph node for deterministic output validation."""
    print("--> [Member: Output Validator (Deterministic Non-LLM)] Auditing schemas, syntax & fields...")

    is_passed, findings = validate_deliverable_deterministic(state)
    status_str = "passed" if is_passed else "failed"

    for f in findings:
        prefix = "  [PASS]" if not f.startswith("CRITICAL:") and not f.startswith("WARNING:") else "  [WARN]" if f.startswith("WARNING:") else "  [FAIL]"
        print(f"{prefix} {f}")

    print(f"--> [Output Validator] Verdict: {status_str.upper()} ({len(findings)} checks performed)")

    return {
        "validation_status": status_str,
        "validation_findings": findings,
        "execution_history": [{
            "node": "output_validator",
            "status": status_str,
            "findings_count": str(len(findings)),
            "critical_errors": str(len([f for f in findings if f.startswith("CRITICAL:")]))
        }]
    }
