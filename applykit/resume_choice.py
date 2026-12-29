"""Pick the resume and swap line strictly from the playbook's "Resume to attach" table.

The table is read at runtime: each row's "The job asks for" text tells us which (role, stack)
it covers, so editing the table in the playbook changes the outcome here.

Everything here is plain code (no AI): the stack is detected from the job title and post,
and the user can always override it by picking the job type.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import settings
from rag.ingest import Playbook, norm_label

# Only real frontend frameworks and "full stack" count. Generic words like "frontend" or "UI"
# mostly appear as "work with our frontend team" in backend posts, so they are ignored.
FRONTEND_TERMS = [r"react(?:\.js|js)?", r"next\.?js", r"angular", r"vue(?:\.js)?", r"svelte",
                  r"full[- ]?stack", r"mern", r"mean stack"]
SPRING_TERMS = [r"java", r"spring(?:\s*boot)?", r"springboot"]
NODE_TERMS = [r"node(?:\.?js)?", r"express(?:\.?js)?", r"nest\.?js", r"mern"]
AI_TERMS = [r"llms?", r"rag", r"langgraph", r"langchain", r"generative ai", r"gen ?ai", r"ai agents?",
            r"ai engineer", r"machine learning", r"ml engineer", r"openai", r"agentic"]


def _find_all(terms: list[str], text: str) -> list[tuple[int, str]]:
    hits = []
    for t in terms:
        for m in re.finditer(rf"(?<![\w.]){t}(?![\w])", text, re.I):
            hits.append((m.start(), m.group(0)))
    return sorted(hits)


def detect_ai(text: str) -> bool:
    return bool(_find_all(AI_TERMS, text))


@dataclass
class ResumeChoice:
    role: str                  # BACKEND | FULL_STACK
    stack: str                 # NODE | SPRING
    resume_file: str
    swap_label: str
    swap_line: str
    reason: str
    warnings: list[str] = field(default_factory=list)
    stack_label: str = ""      # the table's label for this row, e.g. "Backend (Node)", even for AI roles
    ai_role: bool = False


def decide_role(job_text: str, stack_list: list[str] | None = None) -> tuple[str, str]:
    text = " ; ".join(stack_list) if stack_list else job_text
    hits = _find_all(FRONTEND_TERMS, text)
    if hits:
        words = sorted({h[1] for h in hits}, key=str.lower)[:3]
        return "FULL_STACK", f"FULL_STACK because the job asks for {', '.join(words)}"
    return "BACKEND", "BACKEND because the job names no frontend framework"


def decide_stack(job_text: str, stack_list: list[str] | None = None) -> tuple[str, str]:
    text = " ".join(stack_list or []) + " " + job_text
    spring, node = _find_all(SPRING_TERMS, job_text), _find_all(NODE_TERMS, job_text)
    if not spring and not node and stack_list:
        spring, node = _find_all(SPRING_TERMS, text), _find_all(NODE_TERMS, text)
    if spring and not node:
        return "SPRING", f"SPRING because it asks for {spring[0][1]}"
    if node and not spring:
        return "NODE", f"NODE because it asks for {node[0][1]}"
    if not spring and not node:
        return "NODE", "NODE because the job names neither Java/Spring nor Node.js (default)"
    if len(spring) != len(node):
        win = "SPRING" if len(spring) > len(node) else "NODE"
        return win, (f"{win} because the job mentions it more "
                     f"(Java/Spring {len(spring)}x, Node {len(node)}x)")
    win = "SPRING" if spring[0][0] < node[0][0] else "NODE"
    return win, f"{win} because both stacks appear and it is listed first"


def _row_key(asks_for: str) -> tuple[str, str]:
    low = asks_for.lower()
    role = "BACKEND" if "backend only" in low or ("backend" in low and "react" not in low
                                                   and "full stack" not in low) else "FULL_STACK"
    stack = "SPRING" if ("java" in low or "spring" in low) else "NODE"
    return role, stack


def stack_labels(pb: Playbook) -> list[str]:
    """The job types the user can pick, straight from the table ("Backend (Node)", ...)."""
    return [r["swap_label"] for r in pb.resume_table]


def _build(pb: Playbook, row: dict, reason: str, ai_role: bool) -> ResumeChoice:
    role, stack = _row_key(row["asks_for"])
    warnings: list[str] = []
    swap_label = row["swap_label"]
    swap_line = next((line for label, line in pb.swap_lines.items()
                      if norm_label(label) == norm_label(swap_label)), "")
    if ai_role:
        ai = pb.swap_line_for_tag("ai")
        if ai:
            swap_label, swap_line = ai
            reason += "; AI swap line because it is an AI-focused role"
    if not swap_line:
        warnings.append(f"No swap line named '{swap_label}' found under 'Swap line options' in the playbook.")
    resume_file = row["file"]
    if not (settings.path("resumes_dir") / resume_file).exists():
        warnings.append(f"Resume file missing: data/resumes/{resume_file} "
                        "(named in the playbook's 'Resume to attach' table).")
    return ResumeChoice(role, stack, resume_file, swap_label, swap_line, reason, warnings,
                        stack_label=row["swap_label"], ai_role=ai_role)


def choose(pb: Playbook, job_text: str, stack_list: list[str] | None, job_type: str) -> ResumeChoice:
    """Detect role + stack from the text, then look the row up in the table."""
    role, role_reason = decide_role(job_text, stack_list)
    stack, stack_reason = decide_stack(job_text, stack_list)
    row = next((r for r in pb.resume_table if _row_key(r["asks_for"]) == (role, stack)), None)
    if row is None:
        raise ValueError(f"The playbook's 'Resume to attach' table has no row for {role} + {stack}.")
    return _build(pb, row, f"{role_reason}; {stack_reason}", job_type == "ai")


def choose_by_label(pb: Playbook, label: str, ai_role: bool) -> ResumeChoice:
    """The user picked the job type themselves."""
    row = next((r for r in pb.resume_table if norm_label(r["swap_label"]) == norm_label(label)), None)
    if row is None:
        raise ValueError(f'"{label}" is not a job type in the playbook\'s "Resume to attach" table.')
    return _build(pb, row, f"You picked {row['swap_label']}", ai_role)


def missing_resumes(pb: Playbook) -> list[str]:
    d = settings.path("resumes_dir")
    return [r["file"] for r in pb.resume_table if not (d / r["file"]).exists()]
