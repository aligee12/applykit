"""LLM claim-grounding check: every claim about me must map to the resume or the playbook,
every claim about the company to the job post or the user's product note."""
from __future__ import annotations

import settings
from graph.state import Claim, GroundingResult, Problem
from llm.client import get_client


def ground(draft: str, resume_text: str, playbook_lines: str, job_text: str, product_note: str) -> list[Claim]:
    cfg = settings.config()
    msgs = [
        {"role": "system", "content": settings.prompt("grounding_check")},
        {"role": "user", "content": settings.prompt(
            "grounding_input", draft=draft, resume=resume_text, playbook_lines=playbook_lines,
            job_post=job_text, product_note=product_note or "(none)")},
    ]
    # Runs on the fast model: it has its own rate-limit budget, separate from drafting.
    result = get_client().structured(msgs, GroundingResult, fast=True,
                                     temperature=cfg["temperature"]["check"], max_tokens=3000)
    claims = []
    for c in result.claims:
        # Trust but verify: a "SUPPORTED" claim whose quote isn't really in the source is unsupported.
        if c.status == "SUPPORTED" and c.quote:
            haystack = {"resume": resume_text, "playbook": playbook_lines, "job_post": job_text,
                        "product_note": product_note}.get(c.source, "")
            if not _loosely_in(c.quote, haystack):
                c.status, c.note = "UNSUPPORTED", (c.note + " Quoted text not found in the source.").strip()
        # Claims about him that come from his own playbook lines are trusted as they are.
        if c.about == "me" and c.status == "UNSUPPORTED" and (
                _loosely_in(c.claim, playbook_lines) or (c.quote and _loosely_in(c.quote, playbook_lines))):
            c.status, c.source, c.note = "SUPPORTED", "playbook", "From his playbook."
        if c.about == "company" and c.source in ("resume", "playbook") and c.status == "SUPPORTED":
            c.status, c.note = "UNSUPPORTED", (c.note + " Company claims must come from the job post.").strip()
        claims.append(c)
    return claims


def grounding_problems(claims: list[Claim]) -> list[Problem]:
    return [Problem(code="UNSUPPORTED",
                    message=f'Claim without a source: "{c.claim}". {c.note} Remove it or use wording from '
                            f'the {"job post" if c.about == "company" else "resume"}.'.replace("  ", " "))
            for c in claims if c.status == "UNSUPPORTED"]


def _norm(s: str) -> str:
    import re
    return re.sub(r"[^a-z0-9+%]+", " ", s.lower()).strip()


def _loosely_in(quote: str, haystack: str) -> bool:
    """Quote present after normalising punctuation/whitespace; or 80% of its words present."""
    q, h = _norm(quote), _norm(haystack)
    if not q:
        return True
    if q in h:
        return True
    words = q.split()
    hset = set(h.split())
    return sum(w in hset for w in words) / len(words) >= 0.8
