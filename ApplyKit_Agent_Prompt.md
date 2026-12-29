# Build: "ApplyKit", a job-application writing agent (Python, LangGraph, RAG, Groq)

## 1. Goal

Build a small local app that writes job application messages for me. I give it:
- my **playbook** file (`Cover_Letters_and_Messages.md`): my rules, templates, swap lines, sample lines, channel versions, the "Resume to attach" table and the "which version goes where" table,
- my **four resumes** (PDF),
- a **job description** (pasted text),

and it writes the right messages for that job (email cover letter, Indeed, WhatsApp, LinkedIn connection note, LinkedIn message, Upwork proposal). It must follow my playbook exactly, use only facts from my resumes, and suggest what my resume is missing for this job.

The main goal is **quality and honesty, not more words**. Short, specific, true messages beat long ones. The app exists so I don't spend time swapping lines by hand. It must not turn my templates into generic AI text.

## 2. Tech stack (use these)

- Python 3.11+
- **LangGraph** for the pipeline (a state graph with a check-and-revise loop)
- **LLM provider: Groq by default, Gemini optional**, chosen by a setting in `.env`:
  - `LLM_PROVIDER=groq` uses `GROQ_API_KEY`, `GROQ_MODEL` and `GROQ_FAST_MODEL` (via the `groq` SDK or `langchain-groq`)
  - `LLM_PROVIDER=gemini` uses `GEMINI_API_KEY`, `GEMINI_MODEL` and `GEMINI_FAST_MODEL` (via the `google-genai` SDK)
  - Put both behind one small `llm/client.py` so the rest of the code doesn't care which one is used.
  - Default Groq model: a strong current one (for example `llama-3.3-70b-versatile`), but check Groq's current model list first and choose one that is still available. Use a smaller, faster model for classification steps if that helps. Do the same check for Gemini models.
- **Embeddings**: always local, for both providers: `fastembed` or `sentence-transformers` with `BAAI/bge-small-en-v1.5`. No API key is needed for embeddings.
- **Vector store**: Chroma (persistent, local folder) or FAISS
- **PDF text**: `pymupdf` (fallback `pypdf`)
- **UI**: Streamlit, kept minimal (see section 9)
- **Validation**: Pydantic models for every LLM output. Use JSON mode or tool calling for structured steps.
- Config in `.env`. Add `.env.example` and put `.env` in `.gitignore`. Never log or print an API key.

## 3. Input files and folders

Put all input files under a `data/` folder in the project:
- `data/playbook/Cover_Letters_and_Messages.md`: the playbook
- `data/resumes/`: all resume PDFs
- `data/library/`: optional extra notes and past letters

On startup, the app loads everything from these folders automatically, so I don't have to upload anything. The sidebar upload just copies a new file into the right folder. Re-index when any file changes (compare file hashes).

I have four resumes:
- `Syed_Ali_Akbar_Backend_Nodejs.pdf`
- `Syed_Ali_Akbar_Backend_SpringBoot.pdf`
- `Syed_Ali_Akbar_FullStack_Nodejs.pdf`
- `Syed_Ali_Akbar_FullStack_SpringBoot.pdf`

## 4. Choosing the resume and swap line

Choose the resume and swap line ONLY with the "Resume to attach" table in the playbook. Never use your own logic for this. Read the table at runtime, don't hard-code it, so that when I edit the table the app follows the change.

To use the table, decide two things from the job post:
1. **role**: BACKEND or FULL_STACK. Any frontend requirement (React, Next.js, Angular, Vue, UI work) means FULL_STACK.
2. **stack**: NODE or SPRING. Java, Spring or Spring Boot means SPRING. Node.js, Express, NestJS or MERN means NODE. If both appear, use the one listed first or asked for more. If neither appears, use NODE.

For AI-focused roles, use the matching resume and the AI swap line from the playbook.

Show the chosen resume, the swap line and the reason (for example "FULL_STACK because the post asks for React; SPRING because it requires Spring Boot") in the results summary bar.

If a file named in the table is missing from `data/resumes/`, show a clear warning naming the missing file. Don't silently fall back to another resume.

## 5. The most important design rule: what is always sent vs. what is retrieved

Do NOT rely on RAG for rules or core facts. A retrieval miss must never cause a broken rule or a missing fact.

**Always sent in full on every generation call (never retrieved):**
- The "rules" parts of the playbook: the 5 stand-out principles, the warnings (the "work on" vs "built" wording, renaming the resume), the channel rules (length limits, no contact details on Upwork, the 200-character LinkedIn note), the "Resume to attach" table and the "which version goes where" table.
- The full text of the resume chosen for this job (it's 1–2 pages, so it fits).

**Retrieved with RAG (top-k, filtered by metadata):**
- Sample lines from the "Sample lines for the brackets" section (tagged by job type: marketplace, payments, SaaS, AI, scaling, logistics, vague post, etc.)
- Swap lines (tagged: full stack Node / full stack Spring Boot / backend Node / backend Spring Boot / AI)
- Templates per channel (tagged by channel)
- Upwork example proposals (tagged by scenario: fix/finish, dashboard, SaaS MVP)
- Resume bullets from ALL four resumes (tagged by resume file and section), so the agent can find the most relevant real achievement even if it's only in another resume version
- Optional, later: my past sent letters and extra project notes from `data/library/`

**Chunking:** split the playbook by Markdown headings and keep each table row or bullet as its own chunk with metadata (`section`, `channel`, `job_type`, `kind` = rule | template | swap_line | sample_line | example). Split resumes by section and bullet, with metadata (`resume_file`, `section`, `company`, `dates`).

## 6. Order of authority (put this in the system prompt)

When sources disagree, follow this order:
1. **Playbook rules**: always win.
2. **Resume facts**: the only source of claims about me.
3. **Job description**: the only source of claims about the company or role.
4. The model's own style: last, and only to connect the pieces naturally.

The model may rephrase slightly so a sentence reads naturally, but it may not add new claims, new skills, new numbers, new adjectives that make claims ("expert", "seasoned", "passionate"), or new sections.

## 7. LangGraph pipeline

State (Pydantic): `job_text, playbook_text, resumes{file: text}, chosen_resume, role, stack, job_profile, channels, retrieved{}, drafts{channel: text}, check_report{}, revision_count, gap_suggestions, user_inputs (recruiter_name, company, tried_product: bool, product_note)`.

Nodes:

1. **load_inputs**: read the playbook and resumes from `data/`, update the index if files changed, warn about missing resume files.
2. **analyze_job** (structured output): extract `job_title` (exact, as written), `company`, `recruiter_name` if present, `seniority`, `stack` (list), `job_type` (one of the playbook's job types, or `vague`), `is_freelance_client_project` (true for Upwork-style client work), `client_problem` (one sentence in the client's own words), `must_have` and `nice_to_have` requirements, and 1–3 `specific_hooks`: concrete details from the job post usable in the first line. If the post is too vague for a real hook, set `specific_hooks = []`.
3. **choose_resume_and_swap**: decide `role` and `stack` exactly as in section 4, then look up the resume and swap line in the playbook's "Resume to attach" table. Copy the swap line word for word. Output the chosen resume, the swap line and the reason.
4. **choose_channels**: use the channels the user ticked in the UI. If "auto", use the playbook table: client project goes to Upwork; normal job goes to email/Indeed + LinkedIn note + LinkedIn message + WhatsApp.
5. **retrieve**: per channel, retrieve templates, the matching sample lines for `job_type`, and the top 3–5 resume bullets most relevant to `must_have`. Filter by metadata first, then rank by similarity.
6. **draft**: one call per channel. Start from the playbook template **word for word** and fill only the brackets:
   - `[Name]`: recruiter name if known, else "Hi [Company] team," (use the real company name), following the playbook's rules. On Upwork, use "Hi," if no name is known.
   - `[One line about them]`: built from `specific_hooks`, following the pattern of the closest sample line. If there are no hooks, use the playbook's "vague job post" line and flag it in the report: "Add a real detail from their product or post here."
   - The "I tried [product]" line is allowed ONLY if the user ticked `tried_product` and wrote a note.
   - `[SWAP LINE]`: the chosen swap line, unchanged.
   - Bullets: keep the playbook bullets, but you MAY replace one bullet with a more relevant real bullet from the chosen resume if it matches a `must_have` better. Never add a 4th bullet.
   - Upwork: restate `client_problem`, write 3 concrete steps for THIS job, and ask one smart question about their setup. Use BangoPure only as proof that fits their problem. Never copy the example names (Sarah, Ahmed, Daniel) or the example project details.
7. **check** (deterministic code first, then one LLM check). Produce a report per draft:
   - **Length:** email/Indeed body ≤ 130 words; WhatsApp ≤ 70 words; LinkedIn message ≤ 80 words; LinkedIn connection note ≤ 200 characters (hard limit); Upwork ≤ 150 words.
   - **Banned phrases** (case-insensitive list in config): "I am excited to apply", "passionate", "I am confident", "leverage", "dynamic", "fast-paced", "I look forward to hearing from you", "hardworking", "team player", "results-driven", "synergy", "delve", "proven track record" (only allowed if it appears word for word in the resume), plus em dashes ("—") outside the subject line.
   - **No unfilled brackets** except ones deliberately left for the user, which must be listed in the report.
   - **Upwork:** no phone number, email address, or outside contact links (regex check).
   - **Claim grounding** (LLM, structured): list every factual claim in the draft about me. Each must map to a quote from the chosen resume or a playbook line. Any claim without a source is flagged `UNSUPPORTED`. Numbers (1,300+, 320+, 140+, etc.) must match the resume exactly.
   - **BangoPure wording:** team-scale numbers must use "I work on" / "a platform with", not "I built 1,300 endpoints" (playbook warning).
   - **Template fidelity:** compare the draft to its template. If more than about 30% of the non-bracket text was rewritten, or new sentences were added, flag `DRIFT`.
   - **Company claims:** every claim about the company must come from the job post, or from the user's product note.
8. **revise**: if the check failed, send the draft back with the exact list of problems and the instruction "fix only these, change nothing else". Allow at most 2 revisions, then return the best draft with the remaining problems shown to the user. Never hide a failed check.
9. **resume_gaps** (structured output), see section 8.
10. **finalize**: return the drafts, the subject line (pick from the playbook's options), the resume to attach (from the table), the check report and the gap suggestions.

Edges: `load_inputs → analyze_job → choose_resume_and_swap → choose_channels → retrieve → draft → check → (revise → check)* → resume_gaps → finalize`. Run `resume_gaps` in parallel with drafting if that's easy.

## 8. Resume gap suggestions: rules

Compare `must_have`/`nice_to_have` against ALL four resumes (not just the chosen one). Output four groups:

1. **In another resume version, missing from this one**: "Your Spring Boot resume mentions Flyway; this job asks for database migrations. Consider adding it to this version."
2. **On the resume but buried**: the requirement appears, but only in the skills list, not in any bullet. Suggest which existing experience it could be tied to, phrased as a question.
3. **Possibly true but not on any resume**: ask, never assume: "The job asks for AWS. Have you used it, even in a project? If yes, add one bullet about what you did." Never write the bullet as if it were true.
4. **Real gap**: clearly not in my background. Say it plainly and suggest one small, honest way to close it (a small project, a course) only if it appears in several requirements.

Rules: maximum 6 suggestions, most important first. Never suggest inflating numbers, titles or dates. Never invent experience. Each suggestion names the job requirement that triggered it. If the resume already covers the job well, say so in one line instead of making up suggestions.

## 9. The writer's system prompt (put this in `prompts/writer_system.md`)

> You write job application messages for Syed Ali Akbar. You follow his playbook exactly. The playbook is the rulebook, not inspiration.
>
> - Start from the playbook template for the requested channel, word for word. Fill only the brackets. Keep his wording, line breaks, bullets and sign-off.
> - Every claim about him must come from the resume text provided. Every claim about the company must come from the job post. If you can't source it, don't write it.
> - Use the resume and swap line chosen from the playbook's "Resume to attach" table. Never pick your own.
> - Shorter is better. Never add sentences, adjectives, skills, numbers or paragraphs that the template doesn't have.
> - The first line is about them and uses a concrete detail from the job post. If there is none, use the playbook's fallback line and say so.
> - Use plain, natural words. No buzzwords, no flattery, no em dashes.
> - For BangoPure's numbers, say he works on a platform with those numbers, not that he built them alone.
> - Upwork is a proposal about the client's problem, not a cover letter. No contact details in it.
> - If something is missing (recruiter name, a real detail about the company), leave a clearly marked bracket and say what to put there. Never invent it.

## 10. Minimal UI (Streamlit, one page)

Left sidebar:
- Shows the files loaded from `data/` (playbook + the four resumes), with a warning for any missing resume. An upload button copies a new or updated file into the right `data/` folder.
- "Re-index" button and index status (number of chunks, last indexed).
- Provider and model (from `.env`, shown read-only or as a dropdown).

Main area:
- Big text box: "Paste job description".
- Optional inputs: recruiter name, company (auto-filled from the job post, editable), checkbox "I tried their product" plus a short note box.
- Channel checkboxes: Auto / Email / Indeed / WhatsApp / LinkedIn note / LinkedIn message / Upwork.
- "Generate" button with a progress indicator showing the current node.

Results:
- A summary bar: job type, role + stack, chosen resume, swap line, and the reason for the choice.
- One tab per channel: the draft in a copyable text area, its word or character count, and a ✅/⚠️ check status. Expanders: "Problems found", "Sources used" (which resume lines and playbook lines each claim came from), and "Brackets for you to fill".
- A tab "Resume suggestions" with the four groups from section 8.
- Buttons: "Regenerate this channel" and "Make it shorter" (shorter only, never longer).
- Save each run (job title, company, date, chosen resume, drafts) to a local `history/` folder as JSON, with a simple history list in the sidebar.

No login, no database server, no styling work beyond Streamlit defaults.

## 11. Project structure

```
applykit/
  app.py                 # Streamlit UI
  data/
    playbook/            # Cover_Letters_and_Messages.md
    resumes/             # the four resume PDFs
    library/             # optional notes and past letters
  graph/
    state.py             # Pydantic state + output models
    nodes.py             # one function per node
    build.py             # LangGraph wiring
  rag/
    ingest.py            # parse playbook (by heading/table row) and PDFs, chunk + metadata
    store.py             # Chroma/FAISS wrapper, hash-based re-index
    retrieve.py          # metadata-filtered retrieval
  resume_choice.py       # reads the "Resume to attach" table, decides role + stack
  checks/
    rules.py             # deterministic checks: length, banned phrases, brackets, contact regex, em dash
    grounding.py         # LLM claim-grounding check
  llm/
    client.py            # one interface for Groq and Gemini, retries with backoff on 429/5xx, JSON-mode helper
  prompts/
    writer_system.md
    analyze_job.md
    grounding_check.md
    resume_gaps.md
  config.yaml            # limits, banned phrases, model names, top-k
  history/
  tests/
  .env.example
  README.md
```

Keep the prompts in files, not inside Python strings, so I can edit them without touching code.

## 12. Reliability details

- Temperature 0.3 for drafting, 0 for analysis and checks.
- Retry LLM calls on 429/5xx with exponential backoff (Groq's and Gemini's free tiers have rate limits). Show a clear message in the UI if limits are hit.
- Validate every structured output with Pydantic. On a parse failure, retry once with the error message attached.
- Keep token use low: send only the rules sections and the chosen resume in full, plus retrieved chunks, never the whole library.
- Nothing leaves my machine except the calls to the LLM provider.

## 13. Tests (pytest)

- `checks/rules.py`: word and character limits, banned phrases, em dash, leftover brackets, contact details in Upwork.
- Ingest: the playbook splits into the expected sections, and each sample-line table row becomes its own chunk with the right `job_type`.
- Resume choice: four sample job posts (Node backend, Spring backend, MERN full stack, Spring + React full stack) each pick the right resume and swap line from the table; a post with no stack falls back to NODE; a missing resume file produces a warning, not a silent fallback.
- One end-to-end test with a mocked LLM client: a sample marketplace job post must produce an email draft that contains the playbook's marketplace sample-line pattern, the right swap line, the exact resume numbers, and no banned phrases.
- A "drift" test: a draft with an invented skill (for example "Kubernetes", which is not on the resume) must be flagged `UNSUPPORTED`.

## 14. Done when

- I can paste a job post, click Generate, and get correct messages for the chosen channels in under ~30 seconds.
- The right resume of the four is chosen from the playbook table, with the reason shown.
- Every draft passes the checks, or clearly shows what failed.
- Every claim in every draft can be traced to my resume or the job post in the "Sources used" panel.
- The resume suggestions are specific, phrased as questions where unsure, and never invent experience.
- README explains setup (`pip install -r requirements.txt`, filling `.env`, putting files in `data/`, `streamlit run app.py`) and how to edit prompts, banned phrases and limits.

Build it step by step: ingest and retrieval first (with a CLI test that prints the retrieved chunks and the chosen resume for a sample job), then the graph with checks, then the UI. Show me the retrieved chunks, the chosen resume and one generated draft before building the UI.
