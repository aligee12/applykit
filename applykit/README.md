# ApplyKit

A local app that writes job application messages (email/Indeed, WhatsApp, LinkedIn note, LinkedIn message, Upwork) from your playbook and four resumes. Every message is your playbook template with its blanks filled in: the stack lines, the proof bullets, the first line, names, role and company.

**By default nothing uses AI.** A message takes about a second and never hits a rate limit. AI is used only for the options you tick: tailoring the email's first line, resume suggestions, an Upwork proposal, or the "I tried their product" line. Nothing leaves your machine except those AI calls.

## Setup

```powershell
cd applykit
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then put your GROQ_API_KEY (or GEMINI_API_KEY) in .env
```

Put your files in `data/`:

| Folder | What goes there |
|---|---|
| `data/playbook/` | `Cover_Letters_and_Messages.md` |
| `data/resumes/` | the four PDFs named exactly as in the playbook's "Resume to attach" table |
| `data/library/` | optional notes or past letters (stored for later; not used yet) |

Run the app:

```powershell
streamlit run app.py
```

## Using it

| You give | What happens | AI |
|---|---|---|
| Job title + company | Job type from the title (or the one you pick); first line is the playbook's "No job post" line (applying for the role, plus how you handle failures); proofs by your role focus, or the bullets tagged "no post" | none |
| Job title + company + job post | Same, but the first line is the playbook row whose requirement the post really mentions, and the proofs match the post | none |
| + "Tailor the first line with AI" | Only the email's first line is rewritten from a detail in the post, then fact-checked. If the check fails, the playbook line stays | 2 small calls |
| + "Resume suggestions" | Compares the post with all four resumes | 1 call |
| + "I tried their product" + note | The first line is built from your note | 2 small calls |
| Upwork channel + job post | A proposal written around the client's problem, fact-checked | 3+ calls |

**Role focus** (optional) picks the proofs: payments, concurrency, race conditions, security and so on. Without a focus or a post, the three bullets tagged "no post" in the proof bank are used. Full stack jobs always get one frontend proof, and AI-focused roles one AI proof.

**Job type** "Auto" reads the title and post: React, Next.js, Angular, Vue or "full stack" means full stack; Java or Spring means Spring Boot. Otherwise it's Node, as the playbook says. Pick a type yourself to override it.

## Command line

```powershell
python cli.py --title "Java Backend Developer" --company Devstract
python cli.py --post samples\java_backend.txt --company Devstract
python cli.py --title "Backend Developer" --stack "Backend (Node)" --focus payments "race conditions"
python cli.py --post samples\java_backend.txt --title "Java Backend Developer" --tailor --suggest
python cli.py --post samples\upwork_client.txt --channels upwork
```

## Switching provider

Run `pip install google-genai`, then in `.env` set `LLM_PROVIDER=gemini` and fill `GEMINI_API_KEY`. Model names are in `.env` too (`GROQ_MODEL`, `GROQ_FAST_MODEL`, `GEMINI_MODEL`, `GEMINI_FAST_MODEL`). Groq's free plan allows 200,000 tokens a day per model; without the AI options you don't use any.

## Editing behaviour without touching code

- **The playbook is the source.** Templates, option lines (role line, intros, swap lines), the proof bank, the first-line table, subject lines and the resume table are all read from it on every run.
- **Prompts** (AI options only): `prompts/*.md`. Words in `{braces}` are filled in by the app.
- **Banned phrases, length limits, temperatures, max revisions:** `config.yaml`.

## How it works

`load_inputs → understand_job → compose → (tailor_hook ‖ write_upwork ‖ resume_gaps) → finalize`

- `understand_job` and `compose` are plain code: job type, first line, proofs and every blank come from the playbook and what you typed.
- The three steps in brackets run only when asked for. Anything AI writes is fact-checked against your resume, your playbook and the post. Lines from your playbook are trusted as they are.
- Every message gets the free checks: length, banned phrases, em dashes, leftover brackets, contact details on Upwork.
- Brackets left for you look like `[FILL: what to put]` and are listed under "Brackets for you to fill".
- Each run is saved to `history/` as JSON.

## Folder layout

```
app.py            Streamlit UI
cli.py            command line
settings.py       config / .env / prompt loading
resume_choice.py  reads the "Resume to attach" table, detects or takes the job type
graph/            state models, nodes, LangGraph wiring
rag/              parse the playbook + PDFs, pick the first line and proofs
checks/           free rule checks + AI fact check
llm/client.py     one interface for Groq and Gemini with retries
prompts/          all prompt text (AI options only)
```
