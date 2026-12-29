# BangoPure: Work Facts for Applications

Source: the BangoPure project chat, 24 Nov 2026, plus corrections from me the same day (role, production, shipping). Use these facts for swap lines, intros and resume updates.

BangoPure is a UK company. The multi-vendor marketplace is its product. Write "BangoPure's multi-vendor marketplace", never "BangoPure, a marketplace".

Applying for **developer** roles. Use "lead backend developer", always with what it means (build the core, review and approve the team's code). Don't mention the Java version, framework versions, migration tools or "raw SQL / no JPA" in applications; keep those for interviews.

## My role

- **Lead backend developer** from the first commit: **520 of 866 commits** (12 Aug to 23 Nov 2026). Six other people contributed.
- I assign work to the other backend developers, review and approve their code, correct errors I find (including at merge time), fill gaps I find in their code, and help them with decisions while they code. I've also coded parts of features assigned to others.
- **Designed and built myself:** core marketplace (cart, multi-vendor orders, product variants, pagination, error handling), the whole payment system (Stripe Connect, Paystack, Flutterwave, payouts, retries, currency conversion, webhooks), auth rewrite and Google sign-in, returns and wallet-credit refunds, notifications, chat, search and ranking, ads, subscriptions, auctions, giveaways, charity, seller and admin finance APIs, the DPP integration, most Eco Services Hub modules.
- **Shipping integrations (EasyPost, SendCloud):** I started them and built the foundation; another developer then researched what each provider offers so we could adjust.
- **Built on someone else's design or merged their work:** Waste-to-Energy, Food and Pet changes, CI/CD pipeline, Testcontainers setup.
- **Not sure who designed:** Rent & Hire, Materials & Waste, IT Asset Disposal, Wholesale, Local & Hyperlocal, Handmade.

## Numbers (exact)

| | My own part | Whole platform |
|---|---|---|
| API endpoints | 820 | 2,058 (284 controllers) |
| Database tables | 199 (96 migrations) | 566 (389 migrations) |
| Scheduled jobs | 82 | 199 (in 138 classes) |
| Java code | 854 files, ~110,900 lines | 3,066 files, ~358,800 lines |
| Tests | 461 tests in 71 files | 7,147 tests in 932 files |

The backend is **in production**: DevOps deployed one of our branches for production use. No traffic or order numbers to quote yet.

The old playbook figures (1,300+ endpoints, 320+ tables, 140+ jobs) are outdated.

## Core features (most impressive first)

**Multi-vendor payments and payouts**
- A buyer pays once for items from several sellers, and each seller is paid their share.
- Hard problem: double charges, double payouts, and failed payouts undoing successful payments.
- Approach: separate charges and transfers (one charge, one transfer per seller order), idempotency keys on every Stripe call, each payout in its own transaction. Failed payouts retry 5 times over about 7h45m, inside Stripe's idempotency window.
- Result: duplicate transfers are ruled out by design. No traffic numbers to quote yet.

**Checkout and stock**
- Turns a cart into one order split into per-seller parcels.
- Hard problem: overselling under concurrent checkouts, duplicate orders on network retries, stock held by unpaid orders.
- Approach: conditional `UPDATE … WHERE stock >= qty`, an `Idempotency-Key` on checkout, a scheduled job that cancels unpaid orders after 30 minutes and restores stock.

**Returns and wallet credit**
- Buyer files a return, the seller responds, an admin decides, and the buyer gets store credit.
- Hard problem: recovering money from sellers already paid; consistent concurrent wallet use.
- Approach: fixed lock ordering (order row first, then credit notes by id). Recovery reverses the payout, deducts from an unsent payout, or records a seller debt. Sellers with old unpaid debt can't list new items.

**Buyer-currency pricing**
- Shows and charges prices in the buyer's currency.
- Hard problem: the price shown must match the price charged exactly; the rate source can go down.
- Approach: one cached, margined rate shared by display and charge. Every charge freezes the rate, source and date. Conversion stops when rates are older than 72 hours.

**Eco Services Hub** (sealed-bid materials exchange, trade-in and take-back, organisations and procurement, manufacturer scan pages)
- Hard problem: nobody, even admins, may read a sealed bid before the deadline; custody records must be tamper-evident.
- Approach: bids encrypted to a per-RFQ key, unsealed only by a scheduled job; deadlines use the database clock; custody uses a hash-chained, append-only log enforced by a database trigger.

**Real-time chat**
- Messages saved before they're pushed; the push runs only after commit, so a rolled-back message is never delivered. Cursor pagination; access re-checked on every action.

## Hard technical problems solved

- **Payment race:** the expiry job and a late "payment succeeded" webhook could both change the same order. Made the status change a compare-and-set so the first one wins; a payment for an expired order is flagged for manual reconciliation.
- **Payout rollback and duplicate transfers:** a failed payout rolled back the successful payment. Moved each payout into its own transaction in a separate Spring bean and added stable idempotency keys.
- **Stripe API version mismatch:** webhooks returned 500, so paid orders never confirmed. Read only the object id from the raw event and re-fetch through the SDK, so any webhook API version works; defined clear retry-or-ignore responses.
- **Latent 100× overcharge:** amounts were multiplied by 100 for every currency, which would overcharge zero-decimal currencies like JPY. Replaced with currency-aware minor-unit handling.
- **App wouldn't start:** circular bean dependency. Fixed at the source by extracting `PayoutReadiness`, plus a test that catches future cycles.

## Tech used

- **Core:** Spring Boot 4.1, Gradle (Java 21).
- **Spring:** Security as an OAuth2 resource server (RS256 JWT checked against JWKS), `@Transactional` with `REQUIRES_NEW` and `NESTED`, scheduling, WebSocket (STOMP/SockJS), Actuator.
- **Database:** PostgreSQL, Flyway, **raw SQL via `JdbcClient` (not JPA)**. Row locks (`FOR UPDATE`), conditional updates, partial unique indexes, GIN full-text search, `btree_gist` exclusion constraints against double-booking, JSONB.
- **Integrations:** Stripe Connect, Paystack, Flutterwave, Cloudflare R2 (AWS S3 SDK, presigned URLs), EasyPost, SendCloud, Frankfurter exchange rates, OpenPDF.
- **Infrastructure:** Redis (rate limits, rate cache, cross-server chat) and ShedLock, both added by me. Docker and GitHub Actions deploy set up by others.
- **Testing:** JUnit 5, Spring Security test, MockMvc slices. My tests are mostly unit and rule tests; Testcontainers was added by another developer.

## Worth explaining in interviews

- Choosing raw SQL over JPA, and validating by hand without annotations.
- Freeze vs compute: orders store snapshots of prices, fees and exchange rates so history never changes; carts and ratings are computed live.
- Several payment gateways active at once, chosen per seller by country, behind one interface.
- Account deletion anonymises data instead of deleting it, with an outbox for clean-up after commit, so financial records survive.
- Modular monolith: Eco Services kept behind a clear boundary with `tenant_id` on every table, so it can be split out later.
- Fail-closed defaults: stale exchange rates stop conversion; an unavailable recall check blocks the listing.

## Be honest about

- In production, but no traffic numbers yet. Don't claim traffic or scale figures; for jobs and locking say "safe to run on several servers".
- Much of the later work was only compile-checked. It has never run against live Stripe, and parts never ran against Postgres.
- Many commits are AI-assisted session checkpoints. Be ready to walk through these designs without notes.
- Never say JPA.

## One-line summaries (from the project chat)

- **Hard problems:** Fixed payment race conditions, duplicate-payout risks and a latent 100× currency overcharge in a multi-vendor marketplace backend.
- **Ownership:** Main backend developer on a Spring Boot marketplace, writing 520 of 866 commits from the first line of code.
- **Payments:** Built multi-vendor payments with Stripe Connect, Paystack and Flutterwave, including idempotent checkout, payout retries and buyer-currency conversion.
- **Reliability:** Designed retries, idempotency keys, compare-and-set updates and ShedLock-guarded jobs so failures and duplicate events don't corrupt orders or money.
- **Scale:** Created 820 API endpoints, 199 database tables and 82 scheduled jobs in a 2,000-endpoint Java backend.

## Added from chat (the owner's own statements count as facts)

- **Payments:** I built BangoPure's multi-vendor payment system on Stripe Connect, including payouts, **refunds** and currency conversion. (Stated by me in chat on 24 Nov 2026; refunds are part of what I built, not only wallet credit.)

## Features I built myself (listed by me in chat, 24 Nov 2026)

This list is from me and counts as fact. Where it differs from the "not sure who designed" notes above (Rent & Hire, Wholesale and similar), this list wins.

**Core commerce**
- Multi-vendor checkout: one order split across several sellers, with race-safe stock handling.
- Payments and seller payouts through Stripe Connect, Paystack and Flutterwave.
- Buyer currency conversion (28 currencies) on top of a single EUR ledger.
- Returns and refunds paid as wallet credit, with seller debt recovery.
- Guest checkout and idempotent checkout (safe retries from mobile).

**Selling models**
- Timed auctions with proxy bidding and live price updates over WebSocket.
- Rentals with deposit holds, subscriptions ("Subscribe & Save") and giveaways.
- Wholesale and B2B pricing, with verified corporate buyers.
- 14 product categories, each with its own rules: food, pre-loved, organic, electronics recycling and more.

**Trust and compliance**
- Integration with the Digital Product Passport (DPP) service, plus AI-based waste assessment.
- Seller identity checks (KYC) and admin review queues.
- Self-service account deletion that meets GDPR.

**Platform and scale**
- Ready to run on multiple servers (Redis, distributed job locking).
- Shipping aggregators (SendCloud, EasyPost) that buy real labels and track parcels.
- Real-time notifications, buyer-to-store chat, and mobile push through Firebase.
- Paid ads with keyword targeting, search ranking, and admin finance dashboards.

**Service marketplace**
- Booking tradespeople, with escrow payments, a provider calendar and handling of disputes.

**Suggested email picks from the project chat (feature-led, so use with care):** multi-vendor checkout and payouts across three gateways; live auctions with proxy bidding over WebSocket; rentals, subscriptions and B2B wholesale pricing; DPP and AI-based sustainability checks; multi-server readiness with Redis and distributed job locking.
