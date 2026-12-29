"""Pipeline nodes.

Default path (no AI at all): load_inputs -> understand_job -> compose.
Every message is the playbook template with its blanks filled by code: stack lines, proofs,
first line, names. AI runs only for the optional steps:
  - tailor_hook:   rewrite the email's first line from details in the job post (or the
                   "I tried their product" note), then fact-check that one sentence
  - write_upwork:  an Upwork proposal is unique per client (draft -> check -> revise)
  - resume_gaps:   resume suggestions, only when asked for
"""
from __future__ import annotations

import hashlib
import re

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

import resume_choice
import settings
from checks import grounding, rules
from graph.state import (CHANNEL_LABELS, AppState, ChannelResult, CheckReport, GapSuggestions,
                         JobProfile, ResumeChoiceOut)
from llm.client import get_client
from rag import ingest
from rag.retrieve import (as_sentence, pick_hook, proof_for_line, select_for_channel,
                          select_proofs)

# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------

_pb_cache: dict[str, ingest.Playbook] = {}


def playbook(text: str) -> ingest.Playbook:
    key = hashlib.sha1(text.encode()).hexdigest()
    if key not in _pb_cache:
        _pb_cache.clear()
        _pb_cache[key] = ingest.parse_playbook(text)
    return _pb_cache[key]


def _progress(config, msg: str) -> None:
    cb = ((config or {}).get("configurable") or {}).get("progress")
    if cb:
        cb(msg)


def _clean_output(text: str, ctx: dict | None = None) -> str:
    text = text.strip()
    text = re.sub(r"^```[a-z]*\n?|```$", "", text).strip()
    text = re.sub(r"^<<<\s*|\s*>>>$", "", text).strip()
    # plain hyphens and spaces instead of the Unicode look-alikes models like to emit
    text = (text.replace("‑", "-").replace("‐", "-").replace(" ", " ")
            .replace(" ", " "))
    # The swap line is copied word for word by code, never left to the model.
    if ctx and ctx.get("swap_line"):
        text = re.sub(r"\*{0,2}\[SWAP LINE\]\*{0,2}", lambda _: ctx["swap_line"], text)
    return _fit_note(text, ctx)


def _fit_note(text: str, ctx: dict | None) -> str:
    """LinkedIn note over 200 chars: the playbook says drop "at [Company]" when the greeting
    already names the company. Never cut the role or the intro."""
    if ctx and ctx.get("channel") == "linkedin_note" and len(text) > 200 and ctx.get("company"):
        comp = re.escape(ctx["company"])
        if re.search(rf"^Hi {comp} team", text):
            text = re.sub(rf" opening at {comp}\.", " opening.", text, count=1)
    return text


# Template slots filled by code from the playbook's "<name> options" lists, per channel.
SLOT_OPTIONS = {
    "email": [("[ROLE LINE]", "role line")],
    "indeed": [("[ROLE LINE]", "role line")],
    "whatsapp": [("[INTRO]", "whatsapp intro")],
    "linkedin_note": [("[INTRO]", "connection note intro")],
    "linkedin_message": [("[INTRO]", "message intro")],
}


def _template_for(pb: ingest.Playbook, channel: str) -> str:
    return pb.templates.get("email" if channel == "indeed" else channel, "")


def _tried_line(pb: ingest.Playbook) -> str:
    return next((h["line"] for h in pb.hooks if "tried" in h["asks_for"].lower()), "")


def prefill_template(pb: ingest.Playbook, channel: str, choice,
                     proofs: dict | None = None) -> tuple[str, list[str], list[str]]:
    """Put the stack lines and the chosen proofs into the template. Returns
    (template, lines used, warnings)."""
    tmpl = _template_for(pb, channel)
    used, warnings = [], []
    proofs = proofs or {}
    for i, bullet in enumerate(proofs.get("bullets", []), start=1):
        if f"[PROOF {i}]" in tmpl:
            tmpl = tmpl.replace(f"[PROOF {i}]", bullet)
            used.append(bullet)
    msg_proof = proofs.get("message") or proofs.get("hook")
    label0 = choice.stack_label or choice.swap_label
    ready = proofs.get("message_line") or ""  # the playbook's own sentence (no job post)
    if "[PROOF]" in tmpl and (ready or msg_proof):
        line = ready or as_sentence(msg_proof)
        tmpl = tmpl.replace("[PROOF]", line)
        used.append(line)
    label = choice.stack_label or choice.swap_label
    for slot, name in SLOT_OPTIONS.get(channel, []):
        if slot not in tmpl:
            continue
        line = pb.option(name, label, ai=choice.ai_role)
        if line:
            tmpl = tmpl.replace(slot, line)
            used.append(line)
        else:
            warnings.append(f'The playbook has no "{name} options" line for "{label}", so {slot} is left for you.')
    if channel in ("email", "indeed") and choice.swap_line:
        tmpl = re.sub(r"\*{0,2}\[SWAP LINE\]\*{0,2}", lambda _: choice.swap_line, tmpl)
        used.append(choice.swap_line)
    return tmpl, used, warnings


def _names(state: AppState) -> tuple[str, str]:
    jp, ui = state.job_profile, state.user_inputs
    return (ui.recruiter_name.strip() or jp.recruiter_name.strip(), ui.company.strip() or jp.company.strip())


def guess_title(job_text: str) -> str:
    """First non-empty line of the post, minus a trailing " - Company" / "at Company"."""
    for ln in job_text.splitlines():
        ln = ln.strip().strip("#*").strip()
        if ln:
            return re.split(r"\s+[-–|]\s+|\s+at\s+", ln, maxsplit=1)[0].strip()[:80]
    return ""


# --------------------------------------------------------------------------------------
# 1. load_inputs
# --------------------------------------------------------------------------------------

def load_inputs(state: AppState, config=None) -> dict:
    _progress(config, "Loading playbook and resumes")
    pb, _ = ingest.load_playbook()
    resumes = ingest.load_resumes()
    warnings = [f"Resume file missing: data/resumes/{f} (named in the playbook's 'Resume to attach' table)."
                for f in resume_choice.missing_resumes(pb)]
    return {"playbook_text": pb.text, "resumes": resumes, "load_warnings": warnings}


# --------------------------------------------------------------------------------------
# 2. understand_job (plain code)
# --------------------------------------------------------------------------------------

def understand_job(state: AppState, config=None) -> dict:
    _progress(config, "Reading the job (no AI)")
    pb = playbook(state.playbook_text)
    ui = state.user_inputs
    post = state.job_text.strip()
    title = ui.job_title.strip() or guess_title(post) or "[FILL: job title]"
    text = f"{title}\n{post}"
    ai = {"yes": True, "no": False}.get(ui.ai_focused, resume_choice.detect_ai(text))
    if ui.job_type and ui.job_type != "auto":
        c = resume_choice.choose_by_label(pb, ui.job_type, ai)
    else:
        c = resume_choice.choose(pb, text, None, "ai" if ai else "general")
        if not post:
            c.reason = c.reason.replace("the job", "the title") + " (pick the job type to change it)"
    jp = JobProfile(job_title=title, company=ui.company.strip(), recruiter_name=ui.recruiter_name.strip(),
                    job_type="ai" if ai else "general")
    req = [ch for ch in state.requested_channels if ch]
    if not req or "auto" in req:
        chans = ["email", "linkedin_note", "linkedin_message", "whatsapp"]
        chans += [ch for ch in req if ch != "auto" and ch not in chans]
    else:
        chans = req
    return {"job_profile": jp, "choice": ResumeChoiceOut(**c.__dict__), "chosen_resume": c.resume_file,
            "role": c.role, "stack": c.stack, "channels": chans}


# --------------------------------------------------------------------------------------
# 3. compose (plain code): every channel except Upwork, straight from the playbook
# --------------------------------------------------------------------------------------

def _company_line(pb: ingest.Playbook, post: str) -> str:
    """LinkedIn message: the "post mentions payments and integrations" line only when the post
    really does; otherwise the first bracket-free line."""
    low = post.lower()
    neutral = ""
    for line in pb.company_lines:
        if "post mentions" in line.lower():
            if post and "payment" in low and "integration" in low:
                return line  # the post-specific line wins over the neutral one
            continue
        if "[" not in line and not neutral:
            neutral = line
    return neutral or "[FILL: one line about the company or role]"


def _fill_blanks(text: str, channel: str, state: AppState, hook: str, company_line: str) -> str:
    recruiter, company = _names(state)
    title = state.job_profile.job_title
    first = recruiter.split()[0] if recruiter else ""
    if channel == "linkedin_message":
        name = first or "[FILL: their first name]"
    else:
        name = first or (f"{company} team" if company else "[FILL: recruiter name or company]")
    text = text.replace("[HOOK]", hook)
    text = text.replace("[One line about the company or role.]", company_line)
    text = text.replace("[Name]", name).replace("[role]", title)
    text = text.replace("[Company]", company or "[FILL: company name]")
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text)  # no markdown bold in the sent message


def _report(channel: str, draft: str, template: str, trusted: str, notes: list[str]) -> CheckReport:
    rep = rules.run_rules(channel, draft, template, trusted,
                          allowed_new_sentences=rules.allowed_new_sentence_count(template, channel))
    rep.user_brackets += [n[5:] for n in notes if n.startswith("WARN:")]
    rep.passed = not rep.problems
    return rep


def _strip_signature(text: str) -> str:
    """Cut the signature block (the name line and the contact line under it) from the end."""
    start = settings.config().get("signature_start", "")
    i = text.find(start) if start else -1
    return text[:i].rstrip() if i > 0 else text


def _indeed_hook(pb: ingest.Playbook, state: AppState, hook: dict, hook_line: str) -> str:
    """On Indeed the job is already attached to the application, so the "I'd like to apply"
    sentence is dropped: the playbook has a separate "No job post, Indeed" first line for that."""
    if hook.get("kind") != "apply":
        return hook_line
    row = next((h for h in pb.hooks if "no job post" in h["asks_for"].lower()
                and "indeed" in h["asks_for"].lower()), None)
    return _fill_blanks(row["line"], "email", state, "", "") if row else hook_line


def compose(state: AppState, config=None) -> dict:
    _progress(config, "Filling the playbook templates (no AI)")
    pb = playbook(state.playbook_text)
    ui, choice, post = state.user_inputs, state.choice, state.job_text.strip()
    label = choice.stack_label or choice.swap_label

    # first line + proofs
    hook = pick_hook(pb, post, ui.focus)
    if hook["kind"] == "matched":
        linked = proof_for_line(pb, hook["line"])
        proofs = select_proofs(pb, label, ui.focus, post, exclude=(linked,) if linked else (),
                               ai_role=choice.ai_role)
        hook_line, hook["proof"] = hook["line"], linked
    else:
        # the "No job post" line stands on its own; no proof is appended to it
        proofs = select_proofs(pb, label, ui.focus, post, ai_role=choice.ai_role)
        hook_line, hook["proof"] = hook["line"], ""
        if not post:  # with a post, the proof that matches the post is used instead
            proofs["message_line"] = pb.option("message proof", label, ai=choice.ai_role)
    proofs.pop("scores", None)
    proofs["message"] = hook.get("proof") or proofs.get("hook", "")
    hook_line = _fill_blanks(hook_line, "email", state, "", "")  # fill [role] / [Company]
    hook["text"] = hook_line
    company_line = _company_line(pb, post)

    resume_text = state.resumes.get(state.chosen_resume, "")
    _, company = _names(state)
    results, retrieved = {}, {}
    for channel in state.channels:
        if channel == "upwork":
            continue
        template, fixed, warnings = prefill_template(pb, channel, choice, proofs)
        if channel == "indeed":
            template = _strip_signature(template)  # Indeed already attaches your name and contact details
        chan_hook = _indeed_hook(pb, state, hook, hook_line) if channel == "indeed" else hook_line
        draft = _fill_blanks(template, channel, state, chan_hook, company_line)
        ctx = {"channel": channel, "template": template, "fixed_lines": fixed,
               "playbook_lines": "\n".join([template, chan_hook, company_line, *fixed]),
               "resume": resume_text, "job_post": post, "company": company,
               "product_note": ui.product_note if ui.tried_product else "",
               "swap_line": choice.swap_line if channel in ("email", "indeed") else "",
               "notes": [f"WARN:{w}" for w in warnings], "mode": "playbook", "hook": chan_hook}
        draft = _fit_note(draft, ctx)
        trusted = resume_text + "\n" + ctx["playbook_lines"]
        results[channel] = ChannelResult(channel=channel, draft=draft,
                                         report=_report(channel, draft, template, trusted, ctx["notes"]))
        retrieved[channel] = {"ctx": ctx}
    return {"results": results, "retrieved": retrieved, "hook": hook, "proofs": proofs}


# --------------------------------------------------------------------------------------
# 4a. tailor_hook (AI, optional): only the email's first line
# --------------------------------------------------------------------------------------

def tailor_hook(state: AppState, config=None) -> dict:
    ui, post = state.user_inputs, state.job_text.strip()
    tried = ui.tried_product and ui.product_note.strip()
    targets = [c for c in ("email", "indeed") if c in state.results]
    if not targets or not ((ui.tailor_first_line and post) or tried):
        return {}
    _progress(config, "Tailoring the first line (AI)")
    pb = playbook(state.playbook_text)
    current = state.hook.get("text", "")
    proof = state.hook.get("proof") or state.proofs.get("message", "")
    examples = [h["line"] for h in pb.hooks
                if "tried" not in h["asks_for"].lower() and "no job post" not in h["asks_for"].lower()]
    if tried:
        task = (f"He really tried their product. His note: \"{ui.product_note.strip()}\". Use this pattern, "
                f"filled only from his note and the post: {_tried_line(pb)}")
    else:
        task = (f"Name their most specific technical requirement from the post (never a vague one like "
                f"'scalable' or 'clean code') and answer it with this proof of his: \"{proof}\".")
    msgs = [{"role": "system", "content": settings.prompt("writer_system")},
            {"role": "user", "content": settings.prompt(
                "tailor_hook", task=task, examples="\n".join(f"- {e}" for e in examples),
                job_title=state.job_profile.job_title, job_post=post[:4000] or "(no job post)",
                current=current)}]
    line = _clean_output(get_client().complete(msgs, temperature=settings.config()["temperature"]["draft"],
                                               max_tokens=600)).split("\n")[0].strip()
    note = ""
    if not line or len(line.split()) > 30:
        note = "The AI first line was too long or empty, so the playbook line was kept."
    else:
        claims = grounding.ground(line, state.resumes.get(state.chosen_resume, ""),
                                  "\n".join([proof, *examples]), post, ui.product_note if tried else "")
        bad = [c.claim for c in claims if c.status == "UNSUPPORTED"]
        if bad:
            note = "The AI first line made a claim it couldn't back up, so the playbook line was kept: " + "; ".join(bad)
    steps = ["Tailored the first line (AI, 2 small calls)"]
    if note:
        return {"ai_steps": steps, "notes": [note]}
    results = {}
    for c in targets:
        r = state.results[c]
        ctx = state.retrieved[c]["ctx"]
        draft = r.draft.replace(current, line, 1)
        rep = _report(c, draft, ctx["template"],
                      ctx["resume"] + "\n" + ctx["playbook_lines"] + "\n" + line, ctx["notes"])
        rep.notes.append("First line tailored by AI and fact-checked.")
        results[c] = ChannelResult(channel=c, draft=draft, report=rep, history=[r.draft])
        state.retrieved[c]["ctx"]["hook"] = line
    return {"results": results, "ai_steps": steps}


# --------------------------------------------------------------------------------------
# 4b. Upwork (AI): draft -> check -> (revise -> check)*
# --------------------------------------------------------------------------------------

class ChannelState(BaseModel):
    ctx: dict
    draft: str = ""
    report: CheckReport | None = None
    revision_count: int = 0
    history: list[str] = Field(default_factory=list)
    best_draft: str = ""
    best_report: CheckReport | None = None


def draft_node(s: ChannelState) -> dict:
    ctx = s.ctx
    msgs = [{"role": "system", "content": settings.prompt("writer_system")},
            {"role": "user", "content": settings.prompt(
                "draft_channel", channel_label=CHANNEL_LABELS[ctx["channel"]], rules=ctx["rules"],
                template=ctx["template"], fill_instructions=ctx["fill_instructions"], limit=ctx["limit"],
                resume_file=ctx["resume_file"], resume=ctx["resume"], bullets=ctx["bullets"],
                job_post=ctx["job_post"])}]
    text = get_client().complete(msgs, temperature=settings.config()["temperature"]["draft"], max_tokens=1500)
    return {"draft": _clean_output(text, ctx)}


def check_draft(ctx: dict, draft: str) -> CheckReport:
    channel = ctx["channel"]
    # Numbers and phrases from his own playbook lines count as sourced, like the resume.
    fixed = ctx.get("fixed_lines", [])
    trusted = ctx["resume"] + "\n" + "\n".join(fixed)
    rep = rules.run_rules(channel, draft, ctx["template"], trusted,
                          allowed_new_sentences=rules.allowed_new_sentence_count(ctx["template"], channel))
    # Playbook lines that appear unchanged are not sent to the fact check at all.
    to_check = draft
    for line in fixed:
        to_check = to_check.replace(line, "")
    claims = grounding.ground(to_check, ctx["resume"], ctx["playbook_lines"], ctx["job_post"],
                              ctx["product_note"])
    rep.claims = claims
    seen = {p.message for p in rep.problems}
    rep.problems += [p for p in grounding.grounding_problems(claims) if p.message not in seen]
    rep.user_brackets += [n[5:] for n in ctx.get("notes", []) if n.startswith("WARN:")]
    rep.passed = not rep.problems
    return rep


def check_node(s: ChannelState) -> dict:
    rep = check_draft(s.ctx, s.draft)
    upd = {"report": rep}
    if s.best_report is None or len(rep.problems) <= len(s.best_report.problems):
        upd.update(best_draft=s.draft, best_report=rep)
    return upd


def revise_node(s: ChannelState) -> dict:
    ctx = s.ctx
    problems = "\n".join(f"- [{p.code}] {p.message}" for p in s.report.problems)
    msgs = [{"role": "system", "content": settings.prompt("writer_system")},
            {"role": "user", "content": settings.prompt(
                "revise", problems=problems, template=ctx["template"], resume=ctx["resume"],
                job_post=ctx["job_post"], draft=s.draft, fill_instructions=ctx["fill_instructions"],
                fixed_lines="\n".join(f"- {ln}" for ln in ctx.get("fixed_lines", [])) or "(none)")}]
    text = get_client().complete(msgs, temperature=settings.config()["temperature"]["draft"], max_tokens=1500)
    return {"draft": _clean_output(text, ctx), "revision_count": s.revision_count + 1,
            "history": s.history + [s.draft]}


def _route(s: ChannelState) -> str:
    if s.report.passed or s.revision_count >= settings.config().get("max_revisions", 2):
        return END
    return "revise"


def _build_channel_graph():
    g = StateGraph(ChannelState)
    g.add_node("draft", draft_node)
    g.add_node("check", check_node)
    g.add_node("revise", revise_node)
    g.add_edge(START, "draft")
    g.add_edge("draft", "check")
    g.add_conditional_edges("check", _route, {"revise": "revise", END: END})
    g.add_edge("revise", "check")
    return g.compile()


CHANNEL_GRAPH = _build_channel_graph()


def run_channel(ctx: dict) -> ChannelResult:
    out = CHANNEL_GRAPH.invoke(ChannelState(ctx=ctx), {"recursion_limit": 20})
    best_draft = out.get("best_draft") or out.get("draft", "")
    best_report = out.get("best_report") or out.get("report") or CheckReport()
    if isinstance(best_report, dict):
        best_report = CheckReport(**best_report)
    return ChannelResult(channel=ctx["channel"], draft=best_draft, report=best_report,
                         revisions=out.get("revision_count", 0), history=out.get("history", []))


def _upwork_instructions(jp: JobProfile, recruiter: str, hits: dict) -> str:
    lines = [f'- [Name]: write "Hi {recruiter.split()[0]},"' if recruiter
             else '- Greeting: no client name is known, so write just "Hi,".',
             f'- [Restate their problem]: restate the client\'s problem in their own words: "{jp.client_problem}"',
             "- Keep the BangoPure proof sentence only as far as it fits their problem; trim parts that don't.",
             "- [step] x3: three concrete steps for THIS job, based on the post. No generic steps.",
             "- [a smart question about their setup]: one specific question about their setup from the post.",
             "- No phone number, email or links anywhere."]
    ex = hits.get("examples", [])
    if ex:
        lines.append("- For style only, here is a complete example. NEVER copy its names (Sarah, Ahmed, Daniel) "
                     "or its project details:\n<<<\n" + ex[0]["text"] + "\n>>>")
    return "\n".join(lines)


def write_upwork(state: AppState, config=None) -> dict:
    if "upwork" not in state.channels:
        return {}
    post = state.job_text.strip()
    if not post:
        rep = CheckReport(passed=False, user_brackets=["Paste the client's job post: an Upwork proposal "
                                                       "is written around their problem."])
        return {"results": {"upwork": ChannelResult(channel="upwork", report=rep)}}
    _progress(config, "Writing the Upwork proposal (AI)")
    pb = playbook(state.playbook_text)
    msgs = [{"role": "system", "content": settings.prompt(
                "analyze_job", job_types="  - ai: AI product or AI-focused role\n  - general: anything else")},
            {"role": "user", "content": f"JOB POST:\n<<<\n{post}\n>>>"}]
    jp = get_client().structured(msgs, JobProfile, fast=True,
                                 temperature=settings.config()["temperature"]["analysis"], max_tokens=1500)
    resume_text = state.resumes.get(state.chosen_resume, "")
    hits = select_for_channel(pb, "upwork", post, resume_text, state.chosen_resume,
                              jp.must_have + jp.nice_to_have, k=settings.config().get("resume_bullets", 5))
    template = _template_for(pb, "upwork")
    lim = settings.config()["limits"]["upwork"]
    recruiter = state.user_inputs.recruiter_name.strip() or jp.recruiter_name.strip()
    ctx = {"channel": "upwork", "template": template, "fixed_lines": [],
           "fill_instructions": _upwork_instructions(jp, recruiter, hits),
           "playbook_lines": template, "rules": pb.rules_text, "resume_file": state.chosen_resume,
           "resume": resume_text, "bullets": "\n".join(f"- {b}" for b in hits["resume_bullets"]) or "(none)",
           "job_post": post, "product_note": "", "limit": f"at most {lim['max']} {lim['unit']}",
           "notes": [], "swap_line": "", "company": "", "mode": "ai"}
    res = run_channel(ctx)
    return {"results": {"upwork": res}, "retrieved": {**state.retrieved, "upwork": {"ctx": ctx}},
            "ai_steps": [f"Wrote the Upwork proposal (AI, {res.revisions} revision(s))"]}


# --------------------------------------------------------------------------------------
# 4c. resume_gaps (AI, optional)
# --------------------------------------------------------------------------------------

def _resumes_for_gaps(resumes: dict[str, str], chosen: str) -> str:
    """The chosen resume in full, plus only the lines of the other versions that it lacks."""
    def norm(line: str) -> str:
        return " ".join(line.lower().split())
    base = resumes.get(chosen, "")
    seen = {norm(ln) for ln in base.splitlines() if ln.strip()}
    parts = [f"=== {chosen} (the one he will attach, full text) ===\n{base}"]
    for name, text in resumes.items():
        if name == chosen:
            continue
        extra = []
        for ln in text.splitlines():
            if ln.strip() and norm(ln) not in seen:
                extra.append(ln)
                seen.add(norm(ln))
        if extra:
            parts.append(f"=== {name} (only lines not already shown above) ===\n" + "\n".join(extra))
    return "\n\n".join(parts)


def resume_gaps(state: AppState, config=None) -> dict:
    post = state.job_text.strip()
    if not (state.user_inputs.want_suggestions and post):
        return {}
    _progress(config, "Comparing the job with all four resumes (AI)")
    msgs = [{"role": "system", "content": settings.prompt(
                "resume_gaps", chosen_resume=state.chosen_resume, job_post=post[:5000],
                all_resumes=_resumes_for_gaps(state.resumes, state.chosen_resume))},
            {"role": "user", "content": "Return the suggestions."}]
    gaps = get_client().structured(msgs, GapSuggestions, fast=True,
                                   temperature=settings.config()["temperature"]["analysis"], max_tokens=2500)
    # each requirement in one group only (first wins), then the 6-suggestion cap in group order
    budget, seen = 6, set()
    for field in ("in_other_version", "buried", "possibly_true", "real_gap"):
        items = []
        for it in getattr(gaps, field):
            key = it.requirement.strip().lower()
            if key not in seen:
                seen.add(key)
                items.append(it)
        items = items[:budget]
        setattr(gaps, field, items)
        budget -= len(items)
    return {"gap_suggestions": gaps, "ai_steps": ["Resume suggestions (AI, 1 call)"]}


# --------------------------------------------------------------------------------------
# 5. finalize
# --------------------------------------------------------------------------------------

def pick_subject(options: list[str], role: str, stack: str, job_title: str) -> str:
    def find(pred):
        return next((o for o in options if pred(o.lower())), None)
    if role == "FULL_STACK" and stack == "NODE":
        s = find(lambda o: "full stack" in o and "spring" not in o)
    elif role == "FULL_STACK" and stack == "SPRING":
        s = find(lambda o: "full stack" in o and "spring" in o)
    elif role == "BACKEND" and stack == "SPRING":
        s = find(lambda o: "java" in o)
    elif role == "BACKEND" and stack == "NODE":
        s = find(lambda o: "backend" in o and "java" not in o)
    else:
        s = None
    s = s or find(lambda o: "[exact job title]" in o) or (options[0] if options else "")
    return s.replace("[exact job title]", job_title)


def finalize(state: AppState, config=None) -> dict:
    _progress(config, "Done")
    pb = playbook(state.playbook_text)
    subject = pick_subject(pb.subject_options, state.role, state.stack, state.job_profile.job_title)
    return {"subject_line": subject,
            "final": {"subject_line": subject, "resume_to_attach": state.chosen_resume,
                      "channels": state.channels}}


# --------------------------------------------------------------------------------------
# UI helpers: regenerate (Upwork) / shorten (any channel, AI)
# --------------------------------------------------------------------------------------

def regenerate_channel(ctx: dict) -> ChannelResult:
    return run_channel(ctx)


def shorten_channel(ctx: dict, current: ChannelResult) -> tuple[ChannelResult | None, str]:
    cfg = settings.config()
    lim = cfg["limits"].get(ctx["channel"], {"unit": "words", "max": 10_000})
    count = rules.measure(current.draft, lim["unit"])
    target = min(lim["max"], int(count * 0.85))
    msgs = [{"role": "system", "content": settings.prompt("writer_system")},
            {"role": "user", "content": settings.prompt("shorten", count=count, unit=lim["unit"],
                                                        target=target, draft=current.draft)}]
    text = _clean_output(get_client().complete(msgs, temperature=cfg["temperature"]["draft"], max_tokens=1500), ctx)
    if rules.measure(text, lim["unit"]) >= count:
        return None, "The model could not make it shorter without changing it; kept the current version."
    rep = check_draft(ctx, text)
    return ChannelResult(channel=ctx["channel"], draft=text, report=rep, revisions=current.revisions,
                         history=current.history + [current.draft]), ""
