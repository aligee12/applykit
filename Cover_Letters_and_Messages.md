# Cover Letters and Application Messages

Covers all four resumes. The templates stay the same for every job; only the "options" lines, the proof bullets and the first line change (see the "Resume to attach" table). BangoPure is a UK company; the multi-vendor marketplace is its product, so always write "BangoPure's multi-vendor marketplace", never "BangoPure, a marketplace".

## What makes a message get read when everyone uses AI

Most AI applications look the same: "I'm excited to apply…", a list of tools, three generic bullets and nothing a reader can check. A recruiter skims for about six seconds; a hiring manager reads the ones that survive. Yours should do the opposite:

1. **The first line links their need to your proof.** Take their most specific technical requirement and answer it with one real thing you did. Restating their post ("Your role focuses on scalable APIs") is what every AI writes.
2. **Name problems you solved, not tools.** "Spring Boot, PostgreSQL, JWT" is on every application. "Fixed a race between late payment webhooks and an order-expiry job" is not.
3. **Pick the proof for each job.** Choose the three proof bullets that match their requirements. The same three bullets on every application is generic too.
4. **Sell engineering, not the marketplace.** Other companies don't care about seller payouts or auctions. They care about correct money and data, concurrency, integrations, API design, code quality and shipping to production. Mention the marketplace only when the job is about payments, e-commerce or marketplaces.
5. **Every claim must survive an interview.** Real numbers only, and say whether a number is yours or the whole platform's.
6. **Keep it short and the ask easy.** Short lines, three bullets, and a call or a technical task as the next step, not "I look forward to hearing from you."

**What you can claim:**

- Lead backend developer at BangoPure: you build the core features, assign work, and review and approve the other backend developers' code.
- The backend runs in production.
- Your scale: you led the backend from the first commit to 2,000+ endpoints and 560+ tables (the platform totals are 2,058 and 566). Say "led", not "built", with the platform totals. Your own part is 820 endpoints, 199 tables and 82 scheduled jobs; use those only when labelled as yours.
- You started the shipping integrations and built their foundation.
- No traffic or order numbers unless you have real ones.

**Leave out the noise:** framework versions, migration tools, "raw SQL / no JPA" and other details that every developer has or that need an explanation. Keep them for the interview.

**One letter is enough.** Jobs differ by the role line, the swap line and the proof bullets; everything else stays the same.

---

## 1. Main letter: email, Indeed, Rozee, company job portals

**Subject:** pick from the subject line options below.

> Hi [Name],
>
> [HOOK]
>
> [ROLE LINE] Recent work:
>
> - [PROOF 1]
> - [PROOF 2]
> - [PROOF 3]
>
> **[SWAP LINE]**
>
> You can see my work at akbarcodes.vercel.app.
>
> I'm happy to do a short call or a technical task.
>
> Syed Ali Akbar
> 0311-7030931 · linkedin.com/in/aliakbar07

[HOOK] is the first line: their most specific requirement, then your matching proof (see "First line" below). Max 25 words.

**Swap line options:**

- **Full stack (Node):** "Before this I built Next.js/React dashboards and Node.js APIs at MFY Invotech, and I build AI agents with LangGraph and RAG."
- **Full stack (Spring Boot):** "Our backend is Spring Boot, and I've built Next.js and React frontends at MFY Invotech and in my own projects."
- **Backend (Node):** "Before this I built Node.js/Express APIs with Redis caching and JWT/OAuth auth at MFY Invotech."
- **Backend (Spring Boot):** "On the backend I built the parts where mistakes cost money: no double charges, no duplicate payouts, no overselling at checkout."
- **AI-focused roles:** "I've built AI agents with LangGraph and RAG that answer from a company's own data, not generic answers."

**Role line options** (the [ROLE LINE]; it matches their job title):

- **Full stack (Node):** "I'm a full stack developer, currently the lead backend developer at BangoPure, a UK company."
- **Full stack (Spring Boot):** "I'm a full stack developer, currently the lead backend developer at BangoPure, a UK company."
- **Backend (Node):** "I'm the lead backend developer at BangoPure, a UK company, where our backend runs in production."
- **Backend (Spring Boot):** "I'm the lead backend developer at BangoPure, a UK company, where our Spring Boot backend runs in production."

On Indeed, paste the body without the subject line.

### Proof bank

Pick three bullets for each job: the best "core" bullet plus the two that best match the job's requirements. Each bullet is at most 13 words so the letter never needs cutting.

With no job post and no role focus, use the three bullets tagged "no post". They show scale, judgment on other people's code, and real-time engineering, without tying you to payments or any one kind of product.

| Proves | Proof bullet | Use for |
|---|---|---|
| core, scale, API design, database, PostgreSQL, no post | Led our backend from the first commit to 2,000+ endpoints and 560+ tables | all |
| core, code review, code quality, teamwork, mentoring, no post | Review and approve the backend team's code, fixing gaps before they're merged | all |
| payments, payment gateways, third-party integrations, idempotency, Stripe | Built Stripe, Paystack and Flutterwave payments with idempotency keys, so nothing charges twice | all except Backend (Spring Boot) |
| concurrency, transactions, locking, inventory, checkout | Built checkout that can't oversell when many buyers order the same item | all except Backend (Spring Boot) |
| race conditions, transactions, data integrity, debugging, webhooks | Fixed a race between a late webhook and an order-expiry job | all |
| data correctness, billing, currency, bugs | Caught a hidden bug that would have charged 100× too much in JPY | all |
| webhooks, API versioning, integrations, troubleshooting | Kept webhooks working across API versions after a mismatch blocked order confirmations | all |
| shipping, logistics, third-party integrations | Started our shipping integrations (EasyPost, SendCloud) and built their foundation | all |
| security, authentication, authorization, OAuth2, JWT | Rewrote authentication with OAuth2 and JWT, and added Google sign-in | all |
| real-time, WebSockets, auctions, bidding, live updates, no post | Built timed auctions with proxy bidding and live price updates over WebSocket | all |
| real-time, WebSockets, messaging, chat | Built WebSocket chat that only delivers messages after they're saved | all |
| audit, security, compliance, data integrity | Built a tamper-evident audit log, enforced by the database itself | all |
| multi-currency, pricing, billing, exchange rates | Built multi-currency pricing where the price shown always equals the price charged | all |
| scheduled jobs, background processing, async, reliability, retries | Built 82 scheduled jobs, all safe to run on several servers | all |
| error handling, resilience, fault tolerance, reliability | Designed services to stop safely, not guess, when an outside dependency fails | all |
| debugging, code quality, testing, troubleshooting | Fixed a startup-blocking dependency cycle and added a test that stops new ones | all |
| system design, architecture, microservices, modular | Built a modular monolith so one module can become its own service later | all |
| business rules, billing, subscriptions, rentals, wholesale, B2B | Built rentals with deposit holds, subscriptions and wholesale (B2B) pricing | all |
| GDPR, compliance, data privacy, account deletion | Made account deletion GDPR-compliant while keeping financial records intact | all |
| escrow, disputes, service marketplace, booking | Built escrow payments with dispute handling for a service-booking marketplace | all |
| guest checkout, idempotency, mobile, retries | Built guest and idempotent checkout, so mobile retries never create duplicate orders | all |
| KYC, identity verification, admin tools, review queues | Built seller identity checks (KYC) with admin review queues | all |
| DPP, Digital Product Passport, sustainability, waste | Integrated the Digital Product Passport service with AI-based waste assessment | all |
| ledger, accounting, currency conversion, EUR | Converted prices for 28 currencies on top of a single EUR ledger | all |
| frontend, React, React Flow, Redux, Next.js | Built Chatbot Builder, a React Flow workflow editor with an embeddable widget (asklybuilder.vercel.app) | full stack |
| frontend, Next.js, React, dashboards | Built Next.js/React dashboards on top of LangGraph services at MFY Invotech | full stack |
| AI, LLM, RAG, LangGraph, agents | Built a LangGraph RAG agent that answers from a company's own data | all |

## 2. WhatsApp (for recruiter numbers in job posts)

> Assalam o Alaikum [Name], I'm Syed Ali Akbar. I saw your post for the [role] position.
>
> [INTRO]
>
> CV attached. Portfolio: akbarcodes.vercel.app
>
> Would be glad to talk if it's a fit.

**WhatsApp intro options** (the [INTRO]; each keeps the whole message under 70 words):

- **Full stack (Node):** "I'm a full stack developer (Next.js, Node.js), currently the lead backend developer at BangoPure, a UK company, where our backend is in production."
- **Full stack (Spring Boot):** "I'm a full stack developer (Spring Boot, React/Next.js), currently the lead backend developer at BangoPure, a UK company, where our backend is in production."
- **Backend (Node):** "I'm the lead backend developer at BangoPure, a UK company, with our backend in production. Before that I built Node.js/Express APIs at MFY Invotech."
- **Backend (Spring Boot):** "I'm the lead backend developer at BangoPure, a UK company. Our Spring Boot backend is in production, and I led it from the first commit to 2,000+ endpoints, reviewing the team's code."

Send it as one message with the PDF attached, during working hours. Don't paste the full cover letter here.

## 3. LinkedIn

**Connection request** (stays under the 200-character limit):

> Hi [Name], saw the [role] opening at [Company]. [INTRO] Would love to connect.

**Connection note intro options** (the [INTRO]; the note's job is to say clearly who you are, the proof comes after they accept):

- **Full stack (Node):** "I'm a full stack dev (Next.js, Node.js) and lead the backend at BangoPure, a UK company."
- **Full stack (Spring Boot):** "I'm a full stack dev (Spring Boot, React) and lead the backend at BangoPure, a UK company."
- **Backend (Node):** "I lead the backend at BangoPure, a UK company, and built Node.js/Express APIs before that."
- **Backend (Spring Boot):** "I'm a Spring Boot backend developer, leading the production backend at BangoPure, a UK company."
- **AI-focused roles:** "I build LangGraph/RAG agents and lead the backend at BangoPure, a UK company."

If a long job title pushes the note over 200 characters, drop "at [Company]" when the greeting already names the company ("Hi Arbisoft team,"). Never cut the role or the intro.

**Message after they accept, or InMail:**

> Thanks for connecting, [Name]. I applied for the [role] position. [One line about the company or role.]
>
> [INTRO] [PROOF]
>
> Portfolio: akbarcodes.vercel.app. Happy to share more or jump on a quick call.

[PROOF] is the proof bullet that best matches the job, written as a sentence ("I fixed a race…").

**Message intro options** (the [INTRO]):

- **Full stack (Node):** "I lead the production backend at BangoPure, a UK company, and have built Next.js and Node.js apps."
- **Full stack (Spring Boot):** "I lead the production Spring Boot backend at BangoPure, a UK company, and have built React/Next.js apps."
- **Backend (Node):** "I lead the production backend at BangoPure, a UK company, after building Node.js/Express APIs at MFY Invotech."
- **Backend (Spring Boot):** "I lead the production Spring Boot backend at BangoPure, a UK company."
- **AI-focused roles:** "I lead the production backend at BangoPure, a UK company, and build AI agents with LangGraph and RAG."

**Message proof options** (the [PROOF] when there is no job post; with a job post, the proof that matches the post is used instead):

- **Full stack (Node):** "At BangoPure I built multi-vendor checkout, live auctions with proxy bidding, and escrow bookings with disputes."
- **Full stack (Spring Boot):** "I built its multi-vendor checkout, live auctions with proxy bidding, and escrow bookings with disputes."
- **Backend (Node):** "At BangoPure I built multi-vendor checkout, live auctions with proxy bidding, and escrow bookings with disputes."
- **Backend (Spring Boot):** "I built its multi-vendor checkout, live auctions with proxy bidding, and escrow bookings with disputes."

The WhatsApp and LinkedIn messages are basically the same message, so use whichever one fits the platform.

## 4. Upwork (a proposal, not a cover letter)

Upwork clients care about their own project, not your job title. Follow the template in your Upwork plan and use BangoPure only as proof:

> Hi [Name],
>
> [Restate their problem in your own words. Example: "You need sellers paid automatically once an order is delivered, and the current setup does it by hand."]
>
> I've built exactly this. I work on a multi-vendor marketplace where each order is split by seller and paid out through Stripe Connect, with retries if a payout fails.
>
> How I'd approach yours:
> 1. [step]
> 2. [step]
> 3. [step]
>
> One question: [a smart question about their setup].
>
> I can start this week.
> Ali

Don't put your phone number, email or outside links for contact in an Upwork proposal. Upwork doesn't allow sharing contact details before a contract, and it can get your account flagged. Your portfolio link in your profile is fine.

## 5. Follow-up (no reply after 5–7 days)

Most people never follow up, so a short, polite one puts you ahead of most of them. Send it once, on the same channel, and add one proof you didn't use the first time:

> Hi [Name], following up on my application for the [role] role. [One proof that fits their post and wasn't in the first message.] Happy to do a short call or a technical task whenever suits you.

---

## Which version goes where

| Version | Use it for |
|---|---|
| Main letter | Email, Indeed, Rozee, company job portals |
| Short message | WhatsApp, LinkedIn message, InMail |
| Connection note | LinkedIn connection requests only |
| Proposal | Upwork, and any freelance or client-project job |

**Resume to attach (four resumes):**

| The job asks for | Resume to attach | Swap line |
|---|---|---|
| Node.js / Express / NestJS backend only | `Syed_Ali_Akbar_Backend_Nodejs.pdf` | Backend (Node) |
| Java / Spring Boot backend only | `Syed_Ali_Akbar_Backend_SpringBoot.pdf` | Backend (Spring Boot) |
| Node.js + React/Next.js, MERN, or "full stack" | `Syed_Ali_Akbar_FullStack_Nodejs.pdf` | Full stack (Node) |
| Java / Spring Boot + React/Next.js/Angular | `Syed_Ali_Akbar_FullStack_SpringBoot.pdf` | Full stack (Spring Boot) |

If the stack is unclear: use the Full Stack Node.js resume for full stack jobs and the Backend Node.js resume for backend jobs. If the job mentions both Java and Node.js, use whichever it lists first or asks for more. For AI-focused roles, use the matching resume and the AI swap line, plus the AI-focused option wherever a channel has one (otherwise that stack's option).

Whichever letter you send, always rewrite the first line for each job. That one line matters more than everything else here.

---
---

# Sample lines for the brackets

### [Name]

- Use the person who posted the job: the LinkedIn post author, the email signature, or the recruiter's name on WhatsApp.
- If there's no name: **"Hi [Company] team,"**, for example "Hi Arbisoft team,". This is better than "Dear Hiring Manager".
- On Upwork, use the client's first name if it's in the post or their reviews. Otherwise just write "Hi,".

### First line (the [HOOK] in the main letter)

Find their most specific technical requirement (not "scalable", "clean code" or "team player") and answer it with the matching proof, in one or two short sentences.

How the app picks it: with a job post, it uses the row whose requirement the post really mentions, word for word. With no job post, or when nothing matches, it uses the "No job post" line as it is (on Indeed, the "No job post, Indeed" line, without "I'd like to apply…", because the application already shows the role). That line is about how you handle failures, which every backend team cares about, so it doesn't tie you to one kind of product. Rows with brackets ("[product]") and the "tried" row are only used when you ask for an AI-tailored first line, because they need details from the post or your note.

| Their post asks for | First line |
|---|---|
| Auctions | "You mention auctions. I built timed auctions with proxy bidding and live price updates over WebSocket." |
| GDPR | "Your post mentions GDPR. I built account deletion that meets it, and kept financial records intact." |
| Escrow | "You mention escrow. I built escrow payments with dispute handling for a service-booking marketplace." |
| Transaction management, data integrity | "Your post asks for transaction management. I recently fixed a race where a late webhook and a scheduled job could change the same order." |
| Payment gateways, third-party integrations | "You mention payment gateway integrations. I built Stripe, Paystack and Flutterwave payments with idempotency keys, so nothing charges twice." |
| Owning backend services or APIs | "You're looking for someone to own core backend services. I lead the backend at BangoPure and review every change before it's merged." |
| Security, OAuth2, JWT | "Your post asks for OAuth2 and JWT. I rewrote our authentication on both and added Google sign-in." |
| Shipping, logistics integrations | "You mentioned shipping integrations. I started ours, with EasyPost and SendCloud, and built their foundation." |
| Real-time features, WebSockets | "You mention real-time features. I built WebSocket chat that never delivers a message before it's safely saved." |
| Reliability, error handling | "Your post mentions reliability. I design services to stop safely when an outside dependency fails, instead of guessing." |
| System design | "You mention system design. I kept our largest module behind a clear boundary so it can become its own service later." |
| Background jobs, scheduling | "You mention background jobs. I built 82 scheduled jobs that are safe to run on several servers at once." |
| Testing, code quality | "You mention code quality. I review the backend team's code before it's merged and fix problems at their source." |
| AI product | "I saw you're adding an AI assistant to [product]. I've built a RAG agent that answers from a company's own data instead of giving generic replies." |
| You really tried their product | "I tried [product] before applying. The [feature] is smooth, and I'd enjoy working on the backend behind it." Only use this if you really tried it. |
| No job post (only the title) | "I'd like to apply for the [role] role at [Company]. I focus on what happens when things fail: retries, duplicate events, two jobs editing one record." |
| No job post, Indeed (only the title) | "I focus on what happens when things fail: retries, duplicate events, two jobs editing one record." |

### [role] and [Company] (WhatsApp, LinkedIn)

Copy the exact job title from the post, for example "Full Stack Developer (Next.js)" or "Backend Engineer – Node.js". Recruiters search by that title.

### [One line about the company or role] (LinkedIn message)

- "The role looks like a strong match for the backend work I do every day."
- "I like that [Company] builds its own product instead of doing only client work."
- "Your team's work on [product / feature] is what made me apply."
- "The post mentions payments and integrations, which I work on at BangoPure."

### Subject line options (email)

- Java Backend Developer – Syed Ali Akbar | Lead backend developer, Spring Boot in production
- Backend Developer – Syed Ali Akbar | Lead backend developer, Node.js and PostgreSQL
- Full Stack Developer – Syed Ali Akbar | Spring Boot APIs + React
- Full Stack Developer – Syed Ali Akbar (Next.js, Node.js, PostgreSQL)
- Application: [exact job title] – Syed Ali Akbar

---

## Upwork: three complete examples

**A. Fix or finish a Next.js app**

> Hi Sarah,
>
> Your Next.js app is mostly built, but checkout breaks and the dashboard loads slowly, and the last developer left it half done.
>
> I've picked up and finished apps like this before. In my current role I lead a production marketplace backend with Stripe payments.
>
> How I'd approach yours:
> 1. Go through the code and list what's broken, with a fixed quote for each item
> 2. Fix checkout first, since it's costing you sales
> 3. Find the slow dashboard queries and fix them
>
> One question: is the app on Vercel, and can I get access to a staging copy?
>
> I can start this week.
> Ali

**B. Admin dashboard / internal tool**

> Hi Ahmed,
>
> Your team tracks orders and stock in spreadsheets and WhatsApp, and things keep getting missed.
>
> I build systems like this. I work on order and stock management for a multi-vendor marketplace, where stock is reserved safely even when two people order at once.
>
> How I'd approach yours:
> 1. A short call to map how an order moves through your team today
> 2. Build orders and inventory first, with logins for each role
> 3. Add reports and CSV export once the core works
>
> One question: how many people will use it, and do they need different permissions?
>
> I can start this week.
> Ali

**C. SaaS MVP with Stripe billing**

> Hi Daniel,
>
> You need the first working version of your booking SaaS, with sign-up, monthly billing and an admin panel, so you can start onboarding paying customers.
>
> I've built subscriptions and Stripe payments on a production marketplace, including what happens when a payment fails or a plan changes.
>
> How I'd approach yours:
> 1. Agree the scope and milestones before writing code
> 2. Build login, roles and Stripe subscriptions first
> 3. Build the booking feature with a weekly demo so you see progress
>
> One question: do you need a free trial, and should customers be able to switch plans themselves?
>
> I can start this week.
> Ali

**Tip:** In every proposal, the first line should repeat the client's problem in their own words. Clients read it as "this person read my post", and it's what gets the rest of the proposal read.
