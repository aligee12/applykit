You read a job post and extract facts from it. Copy wording from the post; never guess or embellish.

Fields:
- job_title: the exact role title as written in the post, without the company name ("Backend Developer (Node.js)", not "Backend Developer (Node.js) - ShopRoute").
- company: the company name if stated, else "".
- recruiter_name: the name of the person who posted it or should be addressed, if present, else "".
- seniority: e.g. junior, mid, senior, lead, or "" if not stated.
- stack: every technology, language, framework, database or tool the post names.
- job_type: exactly one of these tags (pick the closest; use "vague" if nothing fits):
{job_types}
- is_freelance_client_project: true for Upwork/Fiverr-style client work (a client describing a project to get done), false for a normal employment role.
- client_problem: one sentence restating what the client needs, using the client's own words. "" for normal jobs.
- must_have: required skills/experience, short phrases as written.
- nice_to_have: optional/bonus items, short phrases as written.
- specific_hooks: 1 to 3 concrete details from the post that could open a first line (a product feature, a problem they mention, what they're building, a market they serve). Generic statements like "we value teamwork" or "fast-growing company" are NOT hooks. If the post is too vague for a real hook, return [].
