"""Deterministic checks: length, banned phrases, em dash, brackets, contact details,
team-scale wording, unsupported numbers and template drift."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import settings
from graph.state import CheckReport, Problem

BRACKET_RE = re.compile(r"\[([^\[\]]+)\]")
USER_BRACKET_PREFIX = "FILL:"

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
URL_RE = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|io|app|dev|net|org|co|me|pk|ai|xyz)\b(?:/\S*)?",
                    re.I)
SCALE_NUMBER_RE = re.compile(r"(?<![\w,])\d[\d,]*(?:\+|%)")
BUILT_RE = re.compile(r"\bI(?:'ve| have)?\s+(?:single-handedly\s+)?"
                      r"(?:built|created|developed|engineered|architected|wrote|designed)\b", re.I)


def measure(text: str, unit: str) -> int:
    return len(text) if unit == "chars" else len(re.findall(r"\S+", text))


def body_of(text: str) -> str:
    """The message without its signature block (the email limit is for the body)."""
    sig = settings.config().get("signature_start", "")
    marker = "\n" + sig
    if sig and marker in text:
        return text[:text.rindex(marker)]
    return text


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip(" -•>*\t") for p in parts if len(p.strip(" -•>*\t")) > 3]


def _strip_brackets(text: str) -> str:
    return re.sub(r"\s+", " ", BRACKET_RE.sub(" ", text)).strip()


def drift_ratio(template: str, draft: str) -> float:
    """Share of the template's non-bracket text that is missing from the draft."""
    fixed = _strip_brackets(template)
    body = re.sub(r"\s+", " ", draft)
    if not fixed:
        return 0.0
    sm = SequenceMatcher(None, fixed, body, autojunk=False)
    kept = sum(b.size for b in sm.get_matching_blocks() if b.size >= 8)
    return round(1 - kept / len(fixed), 3)


def new_sentences(template: str, draft: str) -> list[str]:
    """Draft sentences that share little with the template's fixed text."""
    tmpl_words = set(re.findall(r"[a-z0-9']+", _strip_brackets(template).lower()))
    out = []
    for s in _sentences(draft):
        words = re.findall(r"[a-z0-9']+", s.lower())
        if len(words) < 4:
            continue
        overlap = sum(w in tmpl_words for w in words) / len(words)
        if overlap < 0.5:
            out.append(s)
    return out


def run_rules(channel: str, draft: str, template: str, resume_text: str,
              allowed_new_sentences: int = 2) -> CheckReport:
    cfg = settings.config()
    lim = cfg["limits"].get(channel, {"unit": "words", "max": 10_000})
    report = CheckReport(unit=lim["unit"], limit=lim["max"])
    probs: list[Problem] = []

    # ---- length ----
    report.count = measure(body_of(draft) if channel in ("email", "indeed") else draft, lim["unit"])
    if report.count > lim["max"]:
        probs.append(Problem(code="LENGTH",
                             message=f"{report.count} {lim['unit']}, limit is {lim['max']}. "
                                     f"Cut {report.count - lim['max']} {lim['unit']} without adding anything."))

    # ---- banned phrases ----
    low_resume = resume_text.lower()
    allowed = {p.lower() for p in cfg.get("allowed_if_in_resume", [])}
    for phrase in cfg["banned_phrases"]:
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", draft, re.I):
            if phrase.lower() in allowed and phrase.lower() in low_resume:
                continue
            probs.append(Problem(code="BANNED", message=f'Banned phrase "{phrase}". Remove or rephrase it plainly.'))

    # ---- em dash ----
    if "—" in draft:
        probs.append(Problem(code="EM_DASH", message="Contains an em dash (—). Use a comma or a full stop."))

    # ---- brackets ----
    for b in BRACKET_RE.findall(draft):
        if b.strip().upper().startswith(USER_BRACKET_PREFIX):
            report.user_brackets.append(b.strip()[len(USER_BRACKET_PREFIX):].strip())
        else:
            probs.append(Problem(code="BRACKET", message=f'Unfilled bracket "[{b}]". Fill it from the job post, '
                                                         f'or mark it "[FILL: what to put]" if the info is missing.'))

    # ---- Upwork: no contact details ----
    if channel == "upwork":
        for rx, what in ((EMAIL_RE, "email address"), (PHONE_RE, "phone number"), (URL_RE, "link")):
            for m in rx.findall(draft):
                probs.append(Problem(code="CONTACT", message=f'Upwork proposal contains a {what} ("{m.strip()}"). '
                                                             f"Remove it; Upwork forbids contact details."))

    # ---- team-scale wording ----
    team_numbers = cfg.get("team_scale_numbers", [])
    for s in _sentences(draft):
        if any(n in s for n in team_numbers) and BUILT_RE.search(s):
            probs.append(Problem(code="WORDING",
                                 message=f'"{s}" says "I built" next to team-scale numbers. '
                                         f'Use "I work on" / "a platform with" instead.'))

    # ---- numbers must match the resume exactly ----
    for num in sorted(set(SCALE_NUMBER_RE.findall(draft))):
        if num not in resume_text:
            probs.append(Problem(code="UNSUPPORTED",
                                 message=f'The number "{num}" is not in the chosen resume. '
                                         f"Use the resume's exact figure or remove the claim."))

    # ---- template drift ----
    if template:
        ratio = drift_ratio(template, draft)
        extra = new_sentences(template, draft)
        threshold = cfg.get("drift_threshold", 0.3)
        if ratio > threshold:
            probs.append(Problem(code="DRIFT", message=f"About {int(ratio * 100)}% of the template's fixed text was "
                                                       f"rewritten (limit {int(threshold * 100)}%). Restore the "
                                                       f"template wording and fill only the brackets."))
        if len(extra) > allowed_new_sentences:
            probs.append(Problem(code="DRIFT", message="New sentences not in the template: "
                                                       + " | ".join(f'"{e}"' for e in extra[allowed_new_sentences:])))
        report.notes.append(f"Template drift: {int(ratio * 100)}% of fixed text changed.")

    report.problems = probs
    report.passed = not probs
    return report


def allowed_new_sentence_count(template: str, channel: str) -> int:
    """Each bracket may become up to two sentences; one bullet may be swapped for a resume bullet."""
    n = len(BRACKET_RE.findall(template))
    return 2 * n + 1
