"""Pick the playbook pieces each channel needs.

No vector search: every piece in the playbook is tagged (channel, stack, what a proof proves),
so selection is an exact lookup plus simple keyword overlap with the job's requirements.
"""
from __future__ import annotations

import re

from rag.ingest import Playbook, norm_label, parse_resume

_STOP = {"and", "or", "the", "a", "an", "of", "in", "with", "for", "to", "on", "experience", "years",
         "year", "using", "strong", "knowledge", "skills", "ability", "good", "plus", "etc", "core",
         "all", "built", "build", "our", "their", "that", "can't", "work", "its"}


def _stem(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _terms(text: str) -> set[str]:
    text = re.sub(r"micro[\s-]+service", "microservice", text.lower())  # "micro-services" = "microservices"
    words = re.findall(r"[a-z0-9][a-z0-9.+#/-]*", text)
    out = set()
    for w in words:
        w = w.strip(".")
        if w in _STOP or len(w) < 2:
            continue
        out.add(_stem(w))
        for part in re.split(r"[/-]", w):  # "real-time" -> also "real", "time"
            if part and part != w and part not in _STOP and len(part) > 1:
                out.add(_stem(part))
    return out


# --------------------------------------------------------------------------------------
# Proof bank
# --------------------------------------------------------------------------------------

MARKER_TAGS = {"core", "no post"}  # playbook markers, not topics


def _allowed(use_for: str, stack_label: str) -> bool:
    u = use_for.strip().lower()
    if u in ("", "all"):
        return True
    if u.startswith("all except"):
        return norm_label(u[len("all except"):]) != norm_label(stack_label)
    if u == "full stack":
        return stack_label.lower().startswith("full stack")
    return norm_label(u) == norm_label(stack_label)


def _tag_hits(p: dict, terms: set[str]) -> int:
    # a tag counts once, and only if all of its words appear ("data integrity" needs both)
    return sum(1 for t in p["tags"] if t not in MARKER_TAGS and (tt := _terms(t)) and tt <= terms)


def focus_topics(pb: Playbook) -> list[str]:
    """Topics the user can pick as "role focus": the first tag of each proof bullet."""
    seen: list[str] = []
    for p in pb.proofs:
        tags = [t for t in p["tags"] if t not in MARKER_TAGS]
        if tags and tags[0] not in seen:
            seen.append(tags[0])
    return seen


def select_proofs(pb: Playbook, stack_label: str, requirements: list[str], job_text: str,
                  exclude: tuple[str, ...] = (), ai_role: bool = False) -> dict:
    """Pick the proof bullets: the best "core" bullet plus the two best other matches.

    `requirements` are the role-focus topics the user picked (strongest signal); the job post,
    when there is one, adds weight. With neither, the bullets tagged "no post" are used.
    Full stack jobs always get one frontend proof, AI roles one AI proof.
    Returns {"hook": best non-core text, "bullets": [3 texts], "scores": {...}}.
    """
    req = _terms(" ".join(requirements)) or _terms(job_text)
    jt = _terms(job_text)
    pool = [p for p in pb.proofs if _allowed(p["use_for"], stack_label) and p["text"] not in exclude]

    def hits(p: dict) -> int:
        return 3 * _tag_hits(p, req) + _tag_hits(p, jt)

    def score(p: dict) -> float:
        # shared plain words only count once a topic tag already matched; otherwise a word like
        # "data" would pull in an unrelated bullet
        h = hits(p)
        return h + (len(_terms(p["text"]) & req) if h else 0)

    order = {id(p): i for i, p in enumerate(pool)}
    ranked = sorted(pool, key=lambda p: (-score(p), order[id(p)]))
    default = [p for p in pool if "no post" in p["tags"]] if not req else []
    if len(default) >= 3:
        # no post and no focus: the playbook's neutral set (scale, code review, failure care)
        core, picked = default[0], default[1:3]
        others = [p for p in picked if "core" not in p["tags"]] or picked
        hook = others[-1]
    else:
        core = next((p for p in ranked if "core" in p["tags"]), None)
        non_core = [p for p in ranked if "core" not in p["tags"]]
        matched = [p for p in non_core if hits(p) > 0]
        # where the post gives no match, fall back to the playbook's neutral "no post" bullets,
        # then the rest; AI and frontend bullets only appear when the job asks for them
        neutral = [p for p in pool if "no post" in p["tags"] and p is not core and p not in matched]
        rest = [p for p in non_core if p not in matched and p not in neutral
                and not ({"ai", "frontend"} & set(p["tags"]))]
        others = matched + neutral + rest or non_core
        hook = others[0] if others else core
        picked = others[:2]

    slot = [len(picked) - 1]  # replace from the weakest pick backwards

    def ensure(tag: str, needed: bool) -> None:
        if not needed or any(tag in p["tags"] for p in picked):
            return
        best = next((p for p in ranked if tag in p["tags"]), None)
        if not best:
            return
        if slot[0] >= 0:
            picked[slot[0]] = best
            slot[0] -= 1
        else:
            picked.append(best)

    ensure("frontend", stack_label.lower().startswith("full stack"))
    ensure("ai", ai_role)
    bullets = ([core] if core else []) + picked
    return {"hook": hook["text"] if hook else "", "bullets": [p["text"] for p in bullets],
            "scores": {p["text"]: score(p) for p in ranked}}


# --------------------------------------------------------------------------------------
# First line (the [HOOK]) without AI
# --------------------------------------------------------------------------------------

def _phrase_hits(asks_for: str, terms: set[str]) -> int:
    return sum(1 for ph in asks_for.split(",") if (pt := _terms(ph)) and pt <= terms)


def pick_hook(pb: Playbook, job_text: str, focus: list[str]) -> dict:
    """Choose the first line from the playbook's "First line" table.

    - With a job post: the row whose requirement the post actually mentions (best match wins,
      table order breaks ties). Rows with brackets ("[product]") or the "tried" row need AI, so
      they are skipped here.
    - Role focus adds weight to rows about that topic.
    - No job post, or nothing in the post matches: the "No job post" row, used as it is.
    Returns {"line": text, "kind": "matched" | "apply", "row": asks_for}.
    """
    usable = [h for h in pb.hooks
              if "tried" not in h["asks_for"].lower() and "no job post" not in h["asks_for"].lower()
              and "[" not in h["line"]]
    apply_row = next((h for h in pb.hooks if "no job post" in h["asks_for"].lower()
                      and "indeed" not in h["asks_for"].lower()), None)
    jt = _terms(job_text)
    ft = _terms(" ".join(focus))
    best, best_score = None, 0
    if job_text.strip():
        for h in usable:
            post_hits = _phrase_hits(h["asks_for"], jt)
            if not post_hits:
                continue  # the line says "Your post asks for X", so X must really be in the post
            s = post_hits * 2 + _phrase_hits(h["asks_for"], ft) * 3
            if s > best_score:
                best, best_score = h, s
    if best:
        return {"line": best["line"], "kind": "matched", "row": best["asks_for"]}
    line = apply_row["line"] if apply_row else "I'd like to apply for the [role] role at [Company]."
    return {"line": line, "kind": "apply", "row": apply_row["asks_for"] if apply_row else ""}


def proof_for_line(pb: Playbook, line: str) -> str:
    """The proof bullet a first line already tells (so it isn't repeated as a bullet)."""
    lt = _terms(line)
    best = max(pb.proofs, key=lambda p: len(_terms(p["text"]) & lt), default=None)
    return best["text"] if best and len(_terms(best["text"]) & lt) >= 3 else ""


def as_sentence(bullet: str) -> str:
    """'Fixed a race …' -> 'I fixed a race ….' (for the LinkedIn message)."""
    b = bullet.strip().rstrip(".")
    return f"I {b[0].lower()}{b[1:]}." if b else ""


# --------------------------------------------------------------------------------------
# Resume bullets (still offered to the writer as background)
# --------------------------------------------------------------------------------------

def rank_bullets(resume_text: str, resume_file: str, requirements: list[str], k: int = 5) -> list[str]:
    req = _terms(" ".join(requirements))
    bullets = [c.text for c in parse_resume(resume_text, resume_file) if c.metadata["kind"] == "resume_bullet"]
    if not req:
        return bullets[:k]
    scored = sorted(bullets, key=lambda b: len(_terms(b) & req), reverse=True)
    return [b for b in scored if _terms(b) & req][:k]


def best_example(pb: Playbook, job_text: str) -> dict | None:
    if not pb.examples:
        return None
    jt = _terms(job_text)
    return max(pb.examples, key=lambda e: len(_terms(e["scenario"] + " " + e["text"]) & jt))


def select_for_channel(pb: Playbook, channel: str, job_text: str, resume_text: str,
                       resume_file: str, requirements: list[str], k: int = 5) -> dict:
    tmpl_channel = "email" if channel == "indeed" else channel
    out = {"hook_examples": [], "sample_lines": [], "examples": [],
           "resume_bullets": rank_bullets(resume_text, resume_file, requirements, k)}
    if tmpl_channel == "email":
        out["hook_examples"] = [h["line"] for h in pb.hooks if "tried" not in h["asks_for"].lower()]
    elif tmpl_channel == "linkedin_message":
        out["sample_lines"] = list(pb.company_lines)
    elif tmpl_channel == "upwork":
        ex = best_example(pb, job_text)
        out["examples"] = [ex] if ex else []
    return out
