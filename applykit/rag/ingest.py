"""Parse the playbook (Markdown) and resumes (PDF) into structured data and tagged chunks.

Nothing about the playbook's contents is hard-coded: templates, swap lines, sample lines,
tables and subject options are all read from the Markdown at runtime, by heading/marker.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import settings


@dataclass
class Chunk:
    id: str
    text: str
    metadata: dict


# --------------------------------------------------------------------------------------
# Playbook
# --------------------------------------------------------------------------------------

# Channel detection by heading/marker text (lowercased substring -> channel tag).
_TEMPLATE_SECTIONS = [
    ("main letter", "email"),
    ("whatsapp", "whatsapp"),
    ("upwork (a proposal", "upwork"),
]
_LINKEDIN_MARKERS = [("connection request", "linkedin_note"), ("message after they accept", "linkedin_message")]

# Sample-line job types: keyword in the table's first column -> tag
_JOB_TYPE_KEYWORDS = [
    ("marketplace", "marketplace"), ("payments", "payments"), ("fintech", "payments"),
    ("saas", "saas"), ("ai product", "ai"), ("scaling", "scaling"), ("performance", "scaling"),
    ("logistics", "logistics"), ("vague", "vague"), ("know their product", "tried_product"),
]

# Swap-line labels in the playbook -> tag
_SWAP_TAGS = {
    "full stack (node)": "fullstack_node", "full stack (spring boot)": "fullstack_spring",
    "backend (node)": "backend_node", "backend (spring boot)": "backend_spring",
    "ai-focused roles": "ai",
}


def norm_label(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().strip("*:`\"").strip()).lower()


def _job_type_tag(label: str) -> str:
    low = label.lower()
    for kw, tag in _JOB_TYPE_KEYWORDS:
        if kw in low:
            return tag
    return re.sub(r"[^a-z0-9]+", "_", low).strip("_")


def _first_quote(s: str) -> str:
    m = re.search(r'"([^"]+)"', s) or re.search(r"“([^”]+)”", s)
    return m.group(1).strip() if m else s.strip()


def _table_rows(lines: list[str]) -> list[list[str]]:
    rows = []
    for ln in lines:
        if not ln.strip().startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        rows.append(cells)
    return rows[1:] if rows else []  # drop header row


@dataclass
class Playbook:
    text: str
    templates: dict[str, str] = field(default_factory=dict)          # channel -> template
    swap_lines: dict[str, str] = field(default_factory=dict)         # label as written -> line
    sample_lines: list[dict] = field(default_factory=list)           # {job_type, label, line}
    company_lines: list[str] = field(default_factory=list)           # LinkedIn "about the company" lines
    subject_options: list[str] = field(default_factory=list)
    examples: list[dict] = field(default_factory=list)               # {scenario, text}
    resume_table: list[dict] = field(default_factory=list)           # {asks_for, file, swap_label}
    channel_table: list[dict] = field(default_factory=list)          # {version, use_for}
    # Other "X options" lists, e.g. {"whatsapp intro": {"Backend (Node)": "..."}}
    options: dict[str, dict[str, str]] = field(default_factory=dict)
    proofs: list[dict] = field(default_factory=list)                 # {tags, text, use_for}
    hooks: list[dict] = field(default_factory=list)                  # {asks_for, line}
    rules_text: str = ""

    def job_types(self) -> list[tuple[str, str]]:
        return [(s["job_type"], s["label"]) for s in self.sample_lines]

    def option(self, name: str, label: str, ai: bool = False) -> str:
        """Line from the "<name> options" list for a stack label such as "Backend (Node)".
        With ai=True the "AI-focused roles" entry wins when the list has one."""
        opts = {norm_label(k): v for k, v in self.options.get(name, {}).items()}
        if ai and "ai-focused roles" in opts:
            return opts["ai-focused roles"]
        return opts.get(norm_label(label), "")

    def swap_line_for_tag(self, tag: str) -> tuple[str, str] | None:
        for label, line in self.swap_lines.items():
            if _SWAP_TAGS.get(norm_label(label)) == tag:
                return label, line
        return None


def parse_playbook(text: str) -> Playbook:
    pb = Playbook(text=text)
    lines = text.splitlines()
    headings: list[tuple[int, str]] = []
    rules_keep: list[str] = []

    i = 0
    marker = ""          # last bold marker line seen (e.g. "**Swap line options:**")
    in_examples = False
    while i < len(lines):
        ln = lines[i]
        h = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if h:
            level, title = len(h.group(1)), h.group(2).strip()
            headings = [x for x in headings if x[0] < level] + [(level, title)]
            in_examples = "upwork:" in title.lower() and "example" in title.lower()
            marker = ""
            if not in_examples and not _is_retrieved_heading(title):
                rules_keep.append(ln)
            i += 1
            continue

        top = next((t for lvl, t in headings if lvl == 2), "").lower()
        marker_l = marker.lower()
        sub = headings[-1][1].lower() if headings else ""

        if ln.strip().startswith("**") and not ln.strip().startswith(">"):
            marker = ln.strip()

        # ---- blockquotes: templates and Upwork examples ----
        if ln.startswith(">"):
            block = []
            while i < len(lines) and lines[i].startswith(">"):
                block.append(re.sub(r"^> ?", "", lines[i]))
                i += 1
            body = "\n".join(block).strip()
            if in_examples:
                scenario = re.sub(r"[*]", "", marker).strip()
                pb.examples.append({"scenario": scenario, "text": body})
            elif "linkedin" in top:
                for mk, ch in _LINKEDIN_MARKERS:
                    if mk in marker_l:
                        pb.templates[ch] = body
            else:
                for key, ch in _TEMPLATE_SECTIONS:
                    if key in top and ch not in pb.templates:
                        pb.templates[ch] = body
            continue

        if in_examples:
            if ln.strip().lower().startswith("**tip"):
                rules_keep.append(ln)
            i += 1
            continue

        # ---- tables ----
        if ln.strip().startswith("|"):
            tbl = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl.append(lines[i])
                i += 1
            rows = _table_rows(tbl)
            header = tbl[0].lower()
            if "resume to attach" in header:
                for r in rows:
                    pb.resume_table.append({"asks_for": r[0], "file": r[1].strip("` "), "swap_label": r[2]})
                rules_keep.extend(tbl)
            elif "use it for" in header:
                for r in rows:
                    pb.channel_table.append({"version": r[0], "use_for": r[1]})
                rules_keep.extend(tbl)
            elif "proof bullet" in header:
                for r in rows:
                    pb.proofs.append({"tags": [t.strip().lower() for t in r[0].split(",") if t.strip()],
                                      "text": r[1].strip(), "use_for": (r[2] if len(r) > 2 else "all").strip()})
            elif "their post asks for" in header:
                for r in rows:
                    pb.hooks.append({"asks_for": r[0].strip(), "line": _first_quote(r[1]), "note": r[1].strip()})
            elif "job type" in header:
                for r in rows:
                    pb.sample_lines.append({"job_type": _job_type_tag(r[0]), "label": r[0],
                                            "line": r[1]})
            else:
                rules_keep.extend(tbl)
            continue

        # ---- bullets that are retrievable data ----
        bullet = re.match(r"^\s*[-*]\s+(.*)$", ln)
        if bullet and "swap line options" in marker_l:
            m = re.match(r"\*\*(.+?)\*\*\s*(.*)$", bullet.group(1))
            if m:
                pb.swap_lines[m.group(1).strip().rstrip(":")] = _first_quote(m.group(2))
            i += 1
            continue
        if bullet and "options" in marker_l and marker_l.startswith("**"):
            m = re.match(r"\*\*(.+?)\*\*\s*(.*)$", bullet.group(1))
            if m:
                name = norm_label(re.sub(r"\s*options.*$", "", marker_l.strip("*")))
                pb.options.setdefault(name, {})[m.group(1).strip().rstrip(":")] = _first_quote(m.group(2))
            i += 1
            continue
        if bullet and "subject line" in sub:
            pb.subject_options.append(bullet.group(1).strip())
            i += 1
            continue
        if bullet and "about the company or role" in sub:
            pb.company_lines.append(_first_quote(bullet.group(1)))
            i += 1
            continue

        rules_keep.append(ln)
        i += 1

    pb.rules_text = re.sub(r"\n{3,}", "\n\n", "\n".join(rules_keep)).strip()
    return pb


def _is_retrieved_heading(title: str) -> bool:
    t = title.lower()
    return "subject line" in t or "about the company or role" in t


def load_playbook() -> tuple[Playbook, Path]:
    files = sorted(settings.path("playbook_dir").glob("*.md"))
    if not files:
        raise FileNotFoundError("No playbook .md found in data/playbook/")
    f = files[0]
    return parse_playbook(f.read_text(encoding="utf-8")), f


# --------------------------------------------------------------------------------------
# Resumes
# --------------------------------------------------------------------------------------

_SECTION_NAMES = {"summary", "experience", "technical skills", "skills", "projects", "key projects",
                  "education", "key achievements", "achievements", "certifications"}
_DATE_RE = re.compile(r"\b\d{2}/\d{4}\b")


def pdf_text(path: Path) -> str:
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)


def _is_bullet(line: str) -> bool:
    s = line.lstrip()
    return bool(s) and (s[0] in "•▪●◦-*" or (ord(s[0]) > 127 and not s[0].isalnum()))


def _strip_bullet(line: str) -> str:
    s = line.strip()
    while s and (s[0] in "•▪●◦-* " or (ord(s[0]) > 127 and not s[0].isalnum())):
        s = s[1:]
    return s.strip()


def clean_resume_text(raw: str) -> str:
    """Normalise PDF text: replace private-use bullet glyphs with '•' and odd dashes."""
    out = []
    for ln in raw.splitlines():
        if _is_bullet(ln):
            ln = "• " + _strip_bullet(ln)
        out.append(ln.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def parse_resume(text: str, resume_file: str) -> list[Chunk]:
    lines = [ln.rstrip() for ln in text.splitlines()]
    nonempty = [ln for ln in lines if ln.strip()]
    chunks: list[Chunk] = []
    section = "header"
    block: list[str] = []                  # free-text sections (summary, skills, ...)
    entry = {"company": "", "dates": "", "bullets": []}
    entries: list[dict] = []
    current_bullet: list[str] | None = None

    def flush_bullet():
        nonlocal current_bullet
        if current_bullet:
            entry["bullets"].append(" ".join(current_bullet).strip())
        current_bullet = None

    def flush_entry():
        nonlocal entry
        flush_bullet()
        if entry["bullets"]:
            entries.append({**entry, "section": section})
        entry = {"company": "", "dates": "", "bullets": []}

    def flush_block():
        nonlocal block
        body = "\n".join(b for b in block if b.strip()).strip()
        if body and section != "header":
            chunks.append(_resume_chunk(resume_file, section, "", "", body, kind="resume_section"))
        block = []

    for idx, ln in enumerate(nonempty):
        s = ln.strip()
        if s.lower() in _SECTION_NAMES:
            flush_entry()
            flush_block()
            section = s.lower()
            continue
        nxt = nonempty[idx + 1].strip() if idx + 1 < len(nonempty) else ""

        if section in {"experience", "projects", "key projects"}:
            if _is_bullet(s):
                flush_bullet()
                current_bullet = [_strip_bullet(s)]
            elif _DATE_RE.search(s) and len(s) < 60:
                flush_bullet()
                entry["dates"] = s.split("|")[0].strip()
            elif s[0].isupper() and (_is_bullet(nxt) or (_DATE_RE.search(nxt) and len(nxt) < 60)) \
                    and ("," in s or ":" in s):
                flush_entry()
                m = _DATE_RE.search(s)
                if m:  # "Title, Company 08/2026 – Present | Remote" on one line
                    entry["company"] = s[:m.start()].strip()
                    entry["dates"] = s[m.start():].split("|")[0].strip()
                else:
                    entry["company"] = s
            elif current_bullet is not None:
                current_bullet.append(s)
            # else: a location line such as "Remote" / "Islamabad" -> ignore
        else:
            block.append(s)

    flush_entry()
    flush_block()

    for e in entries:
        for b in e["bullets"]:
            chunks.append(_resume_chunk(resume_file, e["section"], e["company"], e["dates"], b,
                                        kind="resume_bullet"))
    return chunks


def _resume_chunk(resume_file, section, company, dates, text, kind) -> Chunk:
    cid = hashlib.sha1(f"{resume_file}|{section}|{text}".encode()).hexdigest()[:16]
    return Chunk(cid, text, {"source": resume_file, "kind": kind, "resume_file": resume_file,
                             "section": section, "company": company, "dates": dates})


def load_resumes() -> dict[str, str]:
    """{file name: cleaned full text} for every PDF in data/resumes/."""
    out = {}
    for f in sorted(settings.path("resumes_dir").glob("*.pdf")):
        out[f.name] = clean_resume_text(pdf_text(f))
    return out
