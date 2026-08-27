"""
doc_write_agent.py
──────────────────
LangGraph node: doc_write

Responsibilities:
1. Ingest task, user prompt, extracted_text (from doc_read/OCR/vision), and RAG context.
2. Detect intended output format (docx, pptx, pdf, md, txt).
3. Call configured DOC_MODEL (default: qwen3:4b) via ChatOllama.
4. Structure the output into title, sections/slides, bullet points, tables, and full markdown.
5. Return doc_title, doc_content, doc_format, doc_sections to AgentState.
"""

import os
import re
import json
import textwrap
from typing import Dict, List, Any, Optional
from pathlib import Path

from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage
from state import AgentState

DOC_MODEL = os.getenv("DOC_MODEL", "qwen3:4b")

SYSTEM_PROMPT = textwrap.dedent("""
    You are an elite sovereign technical writer and enterprise documentation specialist.
    Your mission is to generate comprehensive, professional, highly structured deliverables (reports, presentations, whitepapers, standard operating procedures, documentation).

    Guidelines:
    1. Organize content clearly with an overarching title, structured sections (or slides for presentations), clear headings, detailed analytical paragraphs, bullet points, and relevant data tables.
    2. Adhere strictly to the requested format (docx, pptx, pdf, md).
    3. Ground your document in any provided extracted context or retrieved citations.
    4. Provide the result strictly in valid JSON format matching this schema:
    {
      "title": "Document Title Here",
      "format": "docx" | "pptx" | "pdf" | "md",
      "summary": "Brief executive summary of the document",
      "sections": [
        {
          "heading": "Section or Slide Title",
          "content": "Detailed paragraphs explaining this section.",
          "bullet_points": ["Key takeaway or item 1", "Key takeaway or item 2"],
          "table": {
            "headers": ["Column 1", "Column 2", "Column 3"],
            "rows": [
              ["Data 1A", "Data 1B", "Data 1C"],
              ["Data 2A", "Data 2B", "Data 2C"]
            ]
          },
          "callout": "Important note, caution, or key quote (optional)"
        }
      ],
      "markdown_content": "Full markdown-formatted representation of the complete document."
    }
""")


def detect_requested_format(prompt: str, file_path: Optional[str] = None) -> str:
    """Detects if user requested docx/word, pptx/ppt/presentation, pdf, or md/text."""
    text = (prompt or "").lower()
    fp = (file_path or "").lower()

    if fp.endswith(".docx") or fp.endswith(".doc") or "docx" in text or "word doc" in text or "word file" in text or "word" in text:
        return "docx"
    if fp.endswith(".pptx") or fp.endswith(".ppt") or "pptx" in text or "ppt" in text or "slide" in text or "presentation" in text or "deck" in text or "powerpoint" in text:
        return "pptx"
    if fp.endswith(".pdf") or "pdf" in text or "adobe" in text:
        return "pdf"
    if fp.endswith(".txt") or "text file" in text or "plain text" in text:
        return "txt"
    return "md"


def _fallback_parse_markdown_to_sections(raw_text: str, detected_format: str, default_title: str) -> Dict[str, Any]:
    """Fallback parser that parses raw markdown text into structured sections and tables."""
    lines = raw_text.strip().split("\n")
    title = default_title
    sections: List[Dict[str, Any]] = []
    
    current_heading = "Overview"
    current_paragraphs: List[str] = []
    current_bullets: List[str] = []
    current_table_headers: List[str] = []
    current_table_rows: List[List[str]] = []
    in_table = False

    def flush_section():
        nonlocal current_heading, current_paragraphs, current_bullets
        nonlocal current_table_headers, current_table_rows, in_table
        if current_paragraphs or current_bullets or current_table_headers or current_heading != "Overview":
            sec_dict: Dict[str, Any] = {
                "heading": current_heading,
                "content": "\n\n".join(current_paragraphs).strip(),
                "bullet_points": current_bullets if current_bullets else []
            }
            if current_table_headers and current_table_rows:
                sec_dict["table"] = {
                    "headers": current_table_headers,
                    "rows": current_table_rows
                }
            sections.append(sec_dict)
        current_paragraphs = []
        current_bullets = []
        current_table_headers = []
        current_table_rows = []
        in_table = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        
        # Document title (# Title)
        if stripped.startswith("# ") and title == default_title:
            title = stripped.lstrip("# ").strip()
            continue

        # Section headings (## or ###)
        if stripped.startswith("## ") or stripped.startswith("### ") or stripped.startswith("Slide "):
            flush_section()
            current_heading = stripped.lstrip("# ").strip()
            continue

        # Table rows (| col 1 | col 2 |)
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            # Check if it's separator row (e.g. |---|---|)
            if all(re.match(r"^:?-+:?$", c) for c in cells):
                in_table = True
                continue
            if not in_table and not current_table_headers:
                current_table_headers = cells
            else:
                current_table_rows.append(cells)
            continue
        elif in_table:
            in_table = False

        # Bullet points
        if stripped.startswith("- ") or stripped.startswith("* ") or re.match(r"^\d+\.\s", stripped):
            bullet_text = re.sub(r"^[-*]\s+|\d+\.\s+", "", stripped)
            current_bullets.append(bullet_text)
            continue

        # Normal text paragraph
        current_paragraphs.append(stripped)

    flush_section()

    if not sections:
        sections = [{
            "heading": "Summary & Details",
            "content": raw_text.strip(),
            "bullet_points": []
        }]

    return {
        "title": title,
        "format": detected_format,
        "summary": sections[0]["content"][:200] if sections and sections[0].get("content") else default_title,
        "sections": sections,
        "markdown_content": raw_text
    }


async def doc_write_node(state: AgentState) -> dict:
    """LangGraph node for Document Writing."""
    model_name = state.get("step_models", {}).get("doc_write") or DOC_MODEL
    prompt = state.get("task") or state.get("user_prompt", "")
    file_path = state.get("file_path")
    extracted_text = state.get("extracted_text") or ""
    retrieved_context = state.get("retrieved_context") or ""
    sop_citations = state.get("sop_citations") or []

    detected_format = state.get("doc_format") or detect_requested_format(prompt, file_path)
    print(f"--> [Doc Write] Drafting document deliverable [{detected_format.upper()}] with model [{model_name}]...")

    user_context = f"User Request: {prompt}\nTarget Format: {detected_format}\n"
    if extracted_text:
        user_context += f"\n--- Extracted Document Context ---\n{extracted_text[:4000]}\n"
    if retrieved_context:
        user_context += f"\n--- Retrieved Knowledge Base Context ---\n{retrieved_context[:4000]}\n"
    if sop_citations:
        user_context += f"\n--- SOP Citations ---\n" + "\n".join(sop_citations)

    llm = ChatOllama(model=model_name, temperature=0.2)

    try:
        response = await llm.ainvoke([
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_context)
        ])
        raw_output = str(response.content).strip()

        # Parse JSON
        parsed = None
        json_match = re.search(r"```json\s*(\{.*?\})\s*```", raw_output, re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group(1))
            except Exception:
                pass

        if not parsed:
            # Try raw json without code fences
            try:
                parsed = json.loads(raw_output)
            except Exception:
                pass

        if not parsed:
            # Fallback to parsing markdown representation
            clean_md = re.sub(r"^```(markdown|md)?", "", raw_output).rstrip("`").strip()
            parsed = _fallback_parse_markdown_to_sections(clean_md, detected_format, prompt[:40])

    except Exception as e:
        print(f"--> [Doc Write Error / Fallback] {e}")
        parsed = {
            "title": prompt[:50] or "Executive Deliverable",
            "format": detected_format,
            "summary": f"Documentation generated for task: {prompt}",
            "sections": [
                {
                    "heading": "Executive Summary",
                    "content": f"Task: {prompt}\n\nDeliverable generated based on context.",
                    "bullet_points": ["Automated generation complete", "Review deliverable sections below"]
                }
            ],
            "markdown_content": f"# {prompt[:50]}\n\n## Executive Summary\n\nTask: {prompt}\n"
        }

    doc_title = parsed.get("title") or "Technical Deliverable"
    doc_format = parsed.get("format") or detected_format
    doc_sections = parsed.get("sections") or []
    doc_content = parsed.get("markdown_content") or "\n\n".join(
        [f"## {s.get('heading', '')}\n\n{s.get('content', '')}" for s in doc_sections]
    )

    print(f"--> [Doc Write] Successfully structured '{doc_title}' ({len(doc_sections)} sections, format: {doc_format})")

    return {
        "doc_title": doc_title,
        "doc_format": doc_format,
        "doc_sections": doc_sections,
        "doc_content": doc_content,
        "execution_history": [{
            "node": "doc_write",
            "status": "drafted",
            "model": model_name,
            "format": doc_format,
            "title": doc_title,
            "sections_count": str(len(doc_sections))
        }]
    }
