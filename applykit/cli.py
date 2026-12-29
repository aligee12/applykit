"""Command line.

    python cli.py --title "Java Backend Developer" --company Devstract
    python cli.py --post samples/java_backend.txt --company Devstract
    python cli.py --post samples/java_backend.txt --title "Java Backend Developer" --tailor --suggest
    python cli.py --title "Backend Developer" --stack "Backend (Node)" --focus payments "race conditions"
    python cli.py --post samples/upwork_client.txt --channels upwork

Without --tailor, --suggest or the upwork channel, nothing uses AI.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles


def main() -> None:
    ap = argparse.ArgumentParser(description="Write application messages from the playbook.")
    ap.add_argument("--title", default="", help="job title (guessed from the post if empty)")
    ap.add_argument("--company", default="")
    ap.add_argument("--recruiter", default="")
    ap.add_argument("--post", default="", help="path to a text file with the job post (optional)")
    ap.add_argument("--stack", default="auto", help='"auto" or a job type, e.g. "Backend (Spring Boot)"')
    ap.add_argument("--ai", default="auto", choices=["auto", "yes", "no"], help="AI-focused role?")
    ap.add_argument("--focus", nargs="*", default=[], help="role focus topics, e.g. payments security")
    ap.add_argument("--channels", nargs="*", default=["auto"],
                    help="auto, email, indeed, whatsapp, linkedin_note, linkedin_message, upwork")
    ap.add_argument("--tailor", action="store_true", help="AI: tailor the email's first line")
    ap.add_argument("--suggest", action="store_true", help="AI: resume suggestions")
    a = ap.parse_args()
    if not (a.title or a.post):
        ap.error("give at least --title or --post")

    from graph.build import run
    from graph.state import UserInputs

    post = Path(a.post).read_text(encoding="utf-8") if a.post else ""
    ui = UserInputs(job_title=a.title, company=a.company, recruiter_name=a.recruiter, job_type=a.stack,
                    ai_focused=a.ai, focus=a.focus, tailor_first_line=a.tailor, want_suggestions=a.suggest)
    st = run(post, ui, a.channels, progress=lambda m: print(f"  · {m}"))
    c = st.choice
    print(f"\nResume: {c.resume_file} | job type: {c.stack_label} | {c.reason}")
    print(f"Subject: {st.subject_line}")
    print(f"AI used: {'; '.join(st.ai_steps) or 'none'}")
    for n in st.notes:
        print("NOTE:", n)
    for ch, res in st.results.items():
        rep = res.report
        print(f"\n===== {ch} ({rep.count} {rep.unit} / {rep.limit}) {'PASS' if rep.passed else 'ISSUES'} =====\n{res.draft}")
        for p in rep.problems:
            print(f"  ! [{p.code}] {p.message}")
        for b in rep.user_brackets:
            print(f"  ? fill: {b}")
    if st.gap_suggestions:
        print("\n===== RESUME SUGGESTIONS =====\n" + st.gap_suggestions.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
