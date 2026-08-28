import os
import re
import json
from typing import Optional, List, Dict
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROUTER_MODEL = os.getenv("ROUTER_MODEL", "llama3.1:8b")
router_llm = ChatOllama(model=ROUTER_MODEL, temperature=0)

STEP_MODEL_MAP: Dict[str, str] = {
    "doc_read": os.getenv("VISION_MODEL", "llava"),
    "coding_agent": os.getenv("CODING_MODEL", "qwen2.5-coder:7b"),
    "doc_write": os.getenv("DOC_MODEL", "llama3.1:8b"),
    "chat_agent": os.getenv("ROUTER_MODEL", "llama3.1:latest"),
}

def get_model_for_step(step_name: str) -> str:
    return STEP_MODEL_MAP.get(step_name, ROUTER_MODEL)

def build_step_models(plan: List[str]) -> Dict[str, str]:
    return {step: get_model_for_step(step) for step in plan}

# --- LEVEL 1: REGEX DETERMINISTIC PARSER (<1ms) ---
def level_1_regex_planner(prompt: str, file_path: Optional[str] = None) -> Optional[List[str]]:
    text = (prompt or "").strip().lower()
    has_file = bool(file_path and file_path.strip())

    # Reject obvious gibberish or empty prompts
    if not text or len(text) < 3 or re.fullmatch(r"[^a-zA-Z0-9\s]+", text):
        return []
    if re.fullmatch(r"(.)\1{3,}", text) or text in ["asdf", "asdfg", "asdfgh", "qwerty", "zxcv"]:
        return []

    # Explicit coding ACTION (always goes to coding_agent regardless of context)
    is_coding_action = bool(re.search(
        r"\b(write\s+(a\s+)?(code|script|function|class|program|algorithm)|"
        r"implement|generate\s+code|code\s+(a|the|this)|program\s+(a|the|this)|"
        r"create\s+(a\s+)?(function|class|script)|"
        r"calculate|compute|fibonacci|factorial|leetcode|recursive(ly)?)\b",
        text
    ))
    # Algorithm/CS name WITHOUT a question word → likely also a coding request
    is_algo_name = bool(re.search(r"\b(bfs|dfs|bst|heap|sort|traverse|prime\s+number)\b", text))
    is_question_intent = bool(re.search(r"\b(what|who|when|where|why|how|explain|tell me|describe|define|is\s+a|are\s+a)\b", text))
    is_coding = is_coding_action or (is_algo_name and not is_question_intent)

    is_doc = bool(re.search(r"\b(read|parse|extract|scan|image|pdf|drawing|blueprint|ocr|vision|inspection|sop)\b", text))
    # Only route to doc_write for EXPLICIT document-format requests
    is_doc_writing = bool(re.search(
        r"\b(report|presentation|whitepaper|proposal|dossier|brief|memo|document|docx|pptx|draft\s+a|write\s+a\s+report|create\s+a\s+report|generate\s+a\s+report)\b",
        text
    ))

    # Coding task
    if is_coding and not is_doc:
        print("--> [Planner Tier 1] Plan resolved: coding task -> ['coding_agent']")
        return ["coding_agent"]

    # Document reading/inspection (file attached OR explicit read keywords)
    if is_doc or (has_file and not is_coding):
        print("--> [Planner Tier 1] Plan resolved: document task -> ['doc_read']")
        return ["doc_read"]

    # Explicit formatted document writing (word doc, pptx, report, etc.)
    if is_doc_writing and not is_coding:
        print("--> [Planner Tier 1] Plan resolved: document writing -> ['doc_write']")
        return ["doc_write"]

    # Everything else: general Q&A, explanations, summaries → chat inline
    print("--> [Planner Tier 1] Plan resolved: general question -> ['chat_agent']")
    return ["chat_agent"]

# --- LEVEL 2: LLM SEMANTIC STEP DECOMPOSER ---
PLANNER_SYSTEM_PROMPT = """
You are the central Orchestrator Brain for a Sovereign AI system.
Break down the user task into an ordered JSON list of execution steps from these worker nodes:
- "chat_agent": Answer general questions, explain concepts, write short summaries or casual content INLINE (no file output). Use this for everyday Q&A.
- "coding_agent": Write, run, and test Python code. Use for any programming or calculation task.
- "doc_read": Parse and ingest documents (PDF, DOCX, images). Note: automatically transitions to "doc_write".
- "doc_write": Generate a formal structured deliverable (report, presentation, whitepaper) as a file. Only when user explicitly wants a document file output.

Rules:
1. Prefer "chat_agent" for anything conversational, explanatory, or general.
2. Only use "doc_write" when the user explicitly wants a report/document/pptx/docx output file.
3. If the prompt is unclear or nonsensical, return {"plan": []}.
4. Return ONLY valid JSON: {"plan": ["step1"]}
"""

def generate_execution_plan(user_prompt: str, file_path: Optional[str] = None) -> List[str]:
    has_file = bool(file_path and file_path.strip())

    # Level 1 Check
    quick_plan = level_1_regex_planner(user_prompt, file_path)
    if quick_plan is not None:
        return quick_plan

    # Level 2 Fallback
    print("--> [Planner Tier 2] Conversational prompt. Delegating to LLM semantic planner...")
    try:
        response = router_llm.invoke([
            SystemMessage(content=PLANNER_SYSTEM_PROMPT),
            HumanMessage(content=f"User Task: {user_prompt}\nFile Attached: {has_file}")
        ])
        content = str(response.content).strip()
        if "```json" in content:
            content = content.split("```json")[-1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].strip()

        data = json.loads(content)
        plan = data.get("plan", [])
        return plan if isinstance(plan, list) else []
    except Exception:
        # Default to clarification if unrecognized to prevent wrong outputs
        return []