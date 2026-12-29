"""Pydantic models for the pipeline state and every structured LLM output."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

CHANNELS = ["email", "indeed", "whatsapp", "linkedin_note", "linkedin_message", "upwork"]
CHANNEL_LABELS = {
    "email": "Email", "indeed": "Indeed", "whatsapp": "WhatsApp",
    "linkedin_note": "LinkedIn note", "linkedin_message": "LinkedIn message", "upwork": "Upwork",
}


# ---------------- LLM outputs ----------------

class JobProfile(BaseModel):
    job_title: str = Field(description="Exact job title as written in the post")
    company: str = Field("", description="Company name, empty if not stated")
    recruiter_name: str = Field("", description="Name of the recruiter/poster if present, else empty")
    seniority: str = ""
    stack: list[str] = Field(default_factory=list, description="Technologies the post names")
    job_type: str = Field("vague", description="One of the playbook job types, or 'vague'")
    is_freelance_client_project: bool = False
    client_problem: str = Field("", description="One sentence, in the client's own words")
    must_have: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    specific_hooks: list[str] = Field(default_factory=list,
                                      description="1-3 concrete details from the post usable in a first line")


class Claim(BaseModel):
    claim: str
    about: Literal["me", "company"] = "me"
    source: Literal["resume", "playbook", "job_post", "product_note", "none"] = "none"
    quote: str = Field("", description="Exact supporting quote from the source, empty if none")
    status: Literal["SUPPORTED", "UNSUPPORTED"] = "SUPPORTED"
    note: str = ""


class GroundingResult(BaseModel):
    claims: list[Claim] = Field(default_factory=list)


class GapItem(BaseModel):
    requirement: str = Field(description="The job requirement that triggered this suggestion")
    suggestion: str


class GapSuggestions(BaseModel):
    in_other_version: list[GapItem] = Field(default_factory=list)
    buried: list[GapItem] = Field(default_factory=list)
    possibly_true: list[GapItem] = Field(default_factory=list)
    real_gap: list[GapItem] = Field(default_factory=list)
    covered_well: str = Field("", description="One line if the resume already covers the job well")

    def total(self) -> int:
        return sum(len(x) for x in (self.in_other_version, self.buried, self.possibly_true, self.real_gap))


# ---------------- pipeline data ----------------

_SMALL_WORDS = {"of", "and", "the", "for", "at", "de", "van", "von", "bin", "ibn", "al"}


def tidy_name(name: str) -> str:
    """Capitalise a person or company name typed in lower case: "arbisoft technologies" ->
    "Arbisoft Technologies". Words that already have a capital ("NP", "SendCloud", "McKay") are
    left alone, and small joining words ("of", "and") stay lower case after the first word."""
    words = name.strip().split()
    out = []
    for i, w in enumerate(words):
        if w != w.lower() or (i and w in _SMALL_WORDS):
            out.append(w)  # already has a capital, or a small joining word
        else:
            out.append("-".join(p[:1].upper() + p[1:] for p in w.split("-")))
    return " ".join(out)


class UserInputs(BaseModel):
    job_title: str = ""                  # typed by the user; guessed from the post if empty
    company: str = ""
    recruiter_name: str = ""
    job_type: str = "auto"               # "auto" or a label from the resume table, e.g. "Backend (Node)"
    ai_focused: str = "auto"             # "auto" | "yes" | "no"
    focus: list[str] = Field(default_factory=list)   # role-focus topics from the proof bank
    tailor_first_line: bool = False      # let AI rewrite the first line from the job post
    want_suggestions: bool = False       # run the resume-suggestions step (AI)
    tried_product: bool = False
    product_note: str = ""

    @field_validator("company", "recruiter_name")
    @classmethod
    def _capitalise_names(cls, v: str) -> str:
        return tidy_name(v)


class ResumeChoiceOut(BaseModel):
    role: str = ""
    stack: str = ""
    resume_file: str = ""
    swap_label: str = ""
    swap_line: str = ""
    reason: str = ""
    warnings: list[str] = Field(default_factory=list)
    stack_label: str = ""
    ai_role: bool = False


class Problem(BaseModel):
    code: str                 # LENGTH, BANNED, EM_DASH, BRACKET, CONTACT, WORDING, DRIFT, UNSUPPORTED, ...
    message: str


class CheckReport(BaseModel):
    passed: bool = True
    problems: list[Problem] = Field(default_factory=list)
    user_brackets: list[str] = Field(default_factory=list)   # brackets deliberately left for the user
    notes: list[str] = Field(default_factory=list)           # informational, not failures
    claims: list[Claim] = Field(default_factory=list)        # "Sources used"
    count: int = 0
    unit: str = "words"
    limit: int = 0


class ChannelResult(BaseModel):
    channel: str
    draft: str = ""
    report: CheckReport = Field(default_factory=CheckReport)
    revisions: int = 0
    history: list[str] = Field(default_factory=list)          # earlier versions


def _merge(a: dict, b: dict) -> dict:
    return {**(a or {}), **(b or {})}


class AppState(BaseModel):
    job_text: str
    user_inputs: UserInputs = Field(default_factory=UserInputs)
    requested_channels: list[str] = Field(default_factory=lambda: ["auto"])

    playbook_text: str = ""
    resumes: dict[str, str] = Field(default_factory=dict)
    load_warnings: list[str] = Field(default_factory=list)

    job_profile: JobProfile | None = None
    choice: ResumeChoiceOut | None = None
    chosen_resume: str = ""
    role: str = ""
    stack: str = ""
    channels: list[str] = Field(default_factory=list)
    retrieved: dict = Field(default_factory=dict)

    results: Annotated[dict[str, ChannelResult], _merge] = Field(default_factory=dict)
    gap_suggestions: GapSuggestions | None = None
    hook: dict = Field(default_factory=dict)          # first line: {"line", "kind", "row", "proof"}
    proofs: dict = Field(default_factory=dict)        # {"bullets": [...], "hook": ...}
    ai_steps: Annotated[list[str], lambda a, b: (a or []) + (b or [])] = Field(default_factory=list)
    notes: Annotated[list[str], lambda a, b: (a or []) + (b or [])] = Field(default_factory=list)
    subject_line: str = ""
    final: dict = Field(default_factory=dict)
