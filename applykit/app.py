"""ApplyKit: Streamlit UI.  Run with:  streamlit run app.py"""
from __future__ import annotations

import json
import queue
import re
import threading
import time
from pathlib import Path

import streamlit as st

import resume_choice
import settings
from graph import nodes
from graph.build import run
from graph.state import CHANNEL_LABELS, CHANNELS, AppState, ChannelResult, UserInputs
from llm.client import LLMError, RateLimitError
from rag import ingest
from rag.retrieve import focus_topics

st.set_page_config(page_title="ApplyKit", layout="wide")


# ======================================================================================
# Sidebar
# ======================================================================================

def sidebar() -> None:
    sb = st.sidebar
    sb.title("ApplyKit")

    sb.subheader("Files in data/")
    try:
        pb, pb_file = ingest.load_playbook()
        sb.caption(f"📘 {pb_file.name}")
        for row in pb.resume_table:
            exists = (settings.path("resumes_dir") / row["file"]).exists()
            (sb.caption if exists else sb.warning)(("📄 " if exists else "Missing: ") + row["file"])
    except FileNotFoundError as e:
        sb.error(str(e))

    up = sb.file_uploader("Add or replace a file", type=["md", "pdf", "txt"], accept_multiple_files=False)
    if up is not None:
        kind = sb.radio("It is a…", ["Resume (PDF)", "Playbook (.md)", "Library note"], horizontal=False)
        if sb.button("Save to data/"):
            target = {"Resume (PDF)": "resumes_dir", "Playbook (.md)": "playbook_dir",
                      "Library note": "library_dir"}[kind]
            dest = settings.path(target) / Path(up.name).name
            dest.write_bytes(up.getvalue())
            sb.success(f"Saved {dest.relative_to(settings.ROOT)}")

    sb.subheader("AI model (only for the AI options)")
    model, fast = settings.model_names()
    sb.caption(f"Provider: **{settings.provider()}**  \nModel: `{model}`  \nFast: `{fast}`  \n(change in .env)")

    sb.subheader("History")
    files = sorted(settings.path("history_dir").glob("*.json"), reverse=True)[:30]
    for f in files:
        try:
            h = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        label = f"{h.get('date', '')[:10]} · {h.get('job_title', '?')} @ {h.get('company') or '?'}"
        c_open, c_del = sb.columns([6, 1], vertical_alignment="center")
        if c_open.button(label, key=f"hist_{f.name}", use_container_width=True):
            st.session_state["history_view"] = h
            st.session_state["history_file"] = f.name
        if c_del.button("", key=f"del_{f.name}", icon=":material/delete:", type="tertiary", help="Delete"):
            confirm_delete(f.name, label)


@st.dialog("Delete this entry?", width="small")
def confirm_delete(file_name: str, label: str) -> None:
    """Small confirmation popup. Only files inside the history folder can be deleted."""
    st.caption(label)
    c1, c2 = st.columns(2)
    if c1.button("Delete", type="primary", use_container_width=True):
        target = settings.path("history_dir") / Path(file_name).name
        target.unlink(missing_ok=True)
        if st.session_state.get("history_file") == target.name:  # it was open on the page
            st.session_state.pop("history_view", None)
            st.session_state.pop("history_file", None)
        st.rerun()
    if c2.button("Cancel", use_container_width=True):
        st.rerun()


# ======================================================================================
# Helpers
# ======================================================================================

def save_history(state: AppState) -> None:
    jp = state.job_profile
    data = {
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "job_title": jp.job_title if jp else "",
        "company": state.user_inputs.company,
        "chosen_resume": state.chosen_resume,
        "swap_line": state.choice.swap_line if state.choice else "",
        "subject_line": state.subject_line,
        "ai_steps": state.ai_steps,
        "drafts": {c: r.draft for c, r in state.results.items()},
    }
    slug = re.sub(r"[^a-z0-9]+", "-", f"{data['company']}-{data['job_title']}".lower()).strip("-")[:60]
    path = settings.path("history_dir") / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug or 'job'}.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def run_with_progress(job_text: str, ui: UserInputs, channels: list[str], status) -> AppState:
    """Run the graph in a worker thread. LangGraph calls the progress callback from its own
    threads, and Streamlit only allows UI writes from the page thread, so messages go through a queue."""
    q: queue.Queue = queue.Queue()
    out: dict = {}

    def worker():
        try:
            out["state"] = run(job_text, ui, channels, progress=q.put)
        except Exception as exc:  # noqa: BLE001  (re-raised below on the page thread)
            out["error"] = exc
        finally:
            q.put(None)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    while (msg := q.get()) is not None:
        status.write(msg)
    t.join()
    if "error" in out:
        raise out["error"]
    return out["state"]


def render_channel(ch: str, res: ChannelResult, state: AppState) -> None:
    rep = res.report
    ctx = state.retrieved.get(ch, {}).get("ctx", {})
    from_playbook = ctx.get("mode") == "playbook"
    c1, c2 = st.columns([3, 1])
    c2.metric(f"Length ({rep.unit})", f"{rep.count} / {rep.limit}")
    c2.markdown("✅ All checks passed" if rep.passed else f"⚠️ {len(rep.problems)} problem(s)")
    c2.caption("Filled from your playbook" if from_playbook and not res.history
               else "AI-written parts were fact-checked")
    if res.revisions:
        c2.caption(f"{res.revisions} automatic revision(s)")
    if ch == "email" and state.subject_line:
        c1.text_input("Subject", state.subject_line, key=f"subj_{ch}")
    c1.text_area("Draft", res.draft, height=360, key=f"draft_{ch}_{hash(res.draft)}")

    with st.expander(f"Problems found ({len(rep.problems)})", expanded=not rep.passed):
        if not rep.problems:
            st.write("None.")
        for p in rep.problems:
            st.markdown(f"- **{p.code}** {p.message}")
        for n in rep.notes:
            st.caption(n)
    with st.expander("Sources used"):
        if not rep.claims:
            st.write("Every line comes from your playbook or from what you typed.")
        for cl in rep.claims:
            icon = "✅" if cl.status == "SUPPORTED" else "❌"
            st.markdown(f"{icon} **{cl.claim}**  \n<small>{cl.source}: “{cl.quote}” {cl.note}</small>",
                        unsafe_allow_html=True)
    with st.expander(f"Brackets for you to fill ({len(rep.user_brackets)})", expanded=bool(rep.user_brackets)):
        if not rep.user_brackets:
            st.write("None.")
        for b in rep.user_brackets:
            st.markdown(f"- {b}")

    b1, b2, _ = st.columns([1, 1, 3])
    if ctx and not from_playbook and b1.button("Regenerate (AI)", key=f"regen_{ch}"):
        with st.spinner("Regenerating…"):
            try:
                state.results[ch] = nodes.regenerate_channel(ctx)
                st.rerun()
            except LLMError as e:
                st.error(str(e))
    if ctx and b2.button("Make it shorter (AI)", key=f"short_{ch}"):
        with st.spinner("Shortening…"):
            try:
                new, msg = nodes.shorten_channel(ctx, res)
                if new is None:
                    st.warning(msg)
                else:
                    state.results[ch] = new
                    st.rerun()
            except LLMError as e:
                st.error(str(e))


def render_gaps(state: AppState) -> None:
    g = state.gap_suggestions
    if not g:
        st.write("Not requested. Tick “Resume suggestions” (needs a job post) to get them.")
        return
    if g.covered_well and g.total() == 0:
        st.success(g.covered_well)
    groups = [("In another resume version, missing from this one", g.in_other_version),
              ("On the resume but buried", g.buried),
              ("Possibly true but not on any resume", g.possibly_true),
              ("Real gap", g.real_gap)]
    for title, items in groups:
        st.markdown(f"#### {title}")
        if not items:
            st.caption("None.")
        for it in items:
            st.markdown(f"- **{it.requirement}**: {it.suggestion}")


def render_results(state: AppState) -> None:
    c = state.choice
    st.divider()
    for w in state.load_warnings + (c.warnings if c else []) + state.notes:
        st.warning(w)
    cols = st.columns(4)
    cols[0].markdown(f"**Job type**  \n{c.stack_label}{' · AI-focused' if c.ai_role else ''}")
    cols[1].markdown(f"**Resume to attach**  \n`{c.resume_file}`")
    cols[2].markdown(f"**Swap line** ({c.swap_label})  \n{c.swap_line}")
    cols[3].markdown("**AI used**  \n" + ("; ".join(state.ai_steps) if state.ai_steps else "None, all from your playbook"))
    st.caption(f"Why: {c.reason}")

    labels = [CHANNEL_LABELS[ch] + (" ✅" if state.results[ch].report.passed else " ⚠️")
              for ch in state.results] + ["Resume suggestions"]
    tabs = st.tabs(labels)
    for tab, ch in zip(tabs, state.results):
        with tab:
            render_channel(ch, state.results[ch], state)
    with tabs[-1]:
        render_gaps(state)


# ======================================================================================
# Main
# ======================================================================================

def main() -> None:
    sidebar()
    st.header("Write application messages")

    if "history_view" in st.session_state:
        h = st.session_state["history_view"]
        with st.container(border=True):
            st.markdown(f"**History:** {h.get('job_title')} @ {h.get('company')} · {h.get('date')} · "
                        f"resume `{h.get('chosen_resume')}`")
            for ch, d in h.get("drafts", {}).items():
                st.text_area(CHANNEL_LABELS.get(ch, ch), d, height=200, key=f"hv_{ch}")
            if st.button("Close history view"):
                del st.session_state["history_view"]
                st.session_state.pop("history_file", None)
                st.rerun()

    try:
        pb, _ = ingest.load_playbook()
    except FileNotFoundError as e:
        st.error(str(e))
        return

    # ---- the job ----
    c1, c2, c3 = st.columns(3)
    job_title = c1.text_input("Job title", key="job_title", placeholder="e.g. Java Backend Developer")
    company = c2.text_input("Company", key="company")
    recruiter = c3.text_input("Recruiter name (optional)", key="recruiter")

    job_text = st.text_area("Job post (optional)", height=200, key="job_text",
                            help="Without a post, every message comes straight from your playbook. "
                                 "With one, the app also picks the first line and proofs that match it. "
                                 "Neither uses AI.")
    if job_text.strip() and not job_title.strip():
        if st.button("Use the post's first line as the job title"):
            st.session_state["job_title"] = nodes.guess_title(job_text)
            st.rerun()

    # ---- what to send ----
    c1, c2, c3 = st.columns([2, 1, 3])
    types = ["Auto (from the title and post)"] + resume_choice.stack_labels(pb)
    job_type = c1.selectbox("Job type", types,
                            help="Picks the resume, swap line and intros. Auto reads the title and post.")
    ai_focused = c2.selectbox("AI-focused?", ["Auto", "Yes", "No"])
    focus = c3.multiselect("Role focus (optional)", focus_topics(pb),
                           help="Picks the proofs and, without a post, the proof in the first line. "
                                "Leave empty to let the post (or the playbook's order) decide.")

    st.markdown("**Channels**")
    cols = st.columns(len(CHANNELS) + 1)
    auto = cols[0].checkbox("Auto", value=True, help="Email, LinkedIn note, LinkedIn message and WhatsApp")
    picked = [ch for i, ch in enumerate(CHANNELS)
              if cols[i + 1].checkbox(CHANNEL_LABELS[ch], value=False, disabled=auto and ch != "upwork")]
    channels = ["auto"] + [c for c in picked if c == "upwork"] if auto else picked

    # ---- optional AI ----
    has_post = bool(job_text.strip())
    st.markdown("**Optional AI steps** (only these use AI)")
    a1, a2, a3 = st.columns(3)
    tailor = a1.checkbox("Tailor the first line with AI", disabled=not has_post,
                         help="Rewrites only the email's first line using a detail from the post, then "
                              "fact-checks it. Needs a job post.")
    suggest = a2.checkbox("Resume suggestions", disabled=not has_post,
                          help="Compares the post with all four resumes. Needs a job post.")
    tried = a3.checkbox("I tried their product")
    note = st.text_input("What you noticed about it (one short note)", disabled=not tried)
    if "upwork" in channels and not has_post:
        st.info("Upwork needs the client's job post: the proposal is written around their problem (AI).")

    if st.button("Generate", type="primary",
                 disabled=not (job_title.strip() or has_post) or (not auto and not picked)):
        ui = UserInputs(job_title=job_title, company=company, recruiter_name=recruiter,
                        job_type="auto" if job_type.startswith("Auto") else job_type,
                        ai_focused=ai_focused.lower(), focus=focus, tailor_first_line=tailor,
                        want_suggestions=suggest, tried_product=tried,
                        product_note=note if tried else "")
        with st.status("Working…", expanded=True) as status:
            try:
                state = run_with_progress(job_text, ui, channels, status)
                st.session_state["state"] = state
                save_history(state)
                status.update(label="Done", state="complete", expanded=False)
            except RateLimitError as e:
                status.update(label="Rate limited", state="error")
                st.error(str(e))
            except (LLMError, ValueError, FileNotFoundError) as e:
                status.update(label="Failed", state="error")
                st.error(str(e))

    if "state" in st.session_state:
        render_results(st.session_state["state"])


main()
