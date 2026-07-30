# Architecture

## Production topology

```text
Browser
  |
  | static HTML, CSS, and JavaScript
  v
Cloudflare Pages (Next.js static export)
  |
  | authenticated JSON and fetch-based SSE over HTTPS
  v
Google Cloud Run (FastAPI container)
  |                         |
  | async PostgreSQL        | HTTPS chat-completions
  v                         v
Supabase Session pooler     Groq
  |
  v
PostgreSQL 16 + pgvector + pg_trgm
```

Cloudflare does not proxy chat. The browser calls the Cloud Run API directly.
The two origins therefore require exact credentialed CORS configuration and
cross-site refresh-cookie settings unless custom same-site subdomains are used.

## Stack

| Layer | Implementation |
| --- | --- |
| Web | Next.js App Router, React, TypeScript, Tailwind CSS, static export |
| API | FastAPI, Python 3.12+, Pydantic v2, Uvicorn |
| Persistence | SQLAlchemy 2 async, asyncpg, Alembic |
| Database | PostgreSQL 16, pgvector, pg_trgm |
| Streaming | fetch-based Server-Sent Events |
| Providers | Groq production, deterministic mock tests/dev, optional Ollama |
| Jobs | APScheduler wake-up loop with PostgreSQL-owned rows and locks |
| Local services | Docker Compose PostgreSQL only |
| Production | Cloudflare Pages, Cloud Run, Supabase, Google Secret Manager |

## Primary rule

The backend owns state. The model generates prose.

Provider conversation storage is not durable product memory. PostgreSQL owns
accounts, sessions, companions, conversations, messages, memories, episodes,
continuity threads, relationships, inference usage/reservations, diagnostic
events, and scheduled work.

## Frontend boundary

The frontend is a lightweight authenticated client. It owns:

- responsive presentation and the three-destination information architecture:
  Conversation, Chronicle, and Settings; Chronicle contains Letters, Memories,
  Moments, Relationship, and Threads
- the Eidolon Nocturne token layer, local licensed display/body fonts, and
  deterministic code-native companion sigils
- unsaved form drafts
- current-tab onboarding draft restoration and non-sensitive numeric scroll
  positions
- the in-memory access token
- streamed partial text while a response is in progress
- request cancellation and stale-result guards
- runtime validation before API data enters visible React state
- safe, code-native rendering of the supported rich-text subset; model prose is
  never injected as HTML

It does not own:

- safety or adult eligibility
- durable memory selection
- living-thread extraction, retrieval, and lifecycle
- relationship calculations
- prompts or provider calls
- long-lived session credentials
- canonical conversation or read state

The production build is static. It has no service worker and does not cache
authenticated application data for offline use. Session storage is limited to
an unfinished authored companion draft and numeric conversation scroll offsets;
the app writes only a non-sensitive onboarding-completion marker to local
storage, while startup compatibility code removes legacy auth keys from earlier
deployments. Access tokens, transcripts, memories, relationship state, and
diagnostic payloads are not newly persisted by the client. The normal consumer
shell does not fetch diagnostic payloads. Proactive notes use the normal
owner-scoped inbox API; debug-only forced delivery is not a consumer control.

## Backend boundary

FastAPI owns authentication, origin checks, ownership checks, validation,
database transactions, provider routing, prompt construction, response quality
checks, memory, living-thread, and relationship updates, jobs, export, and safe
diagnostics.

All user-data queries must prove ownership directly or through an owned
companion/conversation. A guessed UUID must not reveal whether another user's
row exists.

## Database boundary

PostgreSQL is authoritative. Flexible JSONB fields hold bounded authored or
derived metadata, while identity, ownership, lifecycle, and frequently queried
state remain relational columns.

Alembic is the only schema evolution path. Cloud Run executes
`alembic upgrade head` before starting Uvicorn. Migration processes share a
PostgreSQL advisory lock so concurrent revision starts do not race.

See [DATA_MODEL.md](DATA_MODEL.md) for the logical model.

## Authentication flow

1. Registration or login validates the browser origin and applies
   PostgreSQL-backed throttles.
   Registration also applies the configured `open`, `closed`, or
   transaction-serialized `single_owner` policy without disclosing existing
   account state.
2. The API returns a short-lived HS256 access token in JSON.
3. The API sets an opaque refresh token in the host-only `eidolon_refresh`
   HttpOnly cookie scoped to `/auth`.
4. The frontend keeps the access token only in memory and sends API requests
   with credentials included.
5. Refresh rotates the stored token and cookie; logout revokes it.

PostgreSQL stores only refresh-token hashes. Access tokens require issuer,
audience, type, subject, token ID, issued-at, not-before, and expiry claims.

With the default `pages.dev` and `run.app` hosts, production uses
`SameSite=None; Secure`. Browsers that prohibit third-party cookies may still
block refresh; same-site custom subdomains are the durable solution.

## Chat flow

1. Authenticate the request and load the owned conversation and companion.
2. Validate content mode, privacy mode, message bounds, and hard safety rules.
3. Persist the accepted user message and its privacy provenance.
4. Infer bounded intent, subtext, mixed emotion, stakes, humour/sarcasm, and
   retrieve only relevant relationship state, scoped boundaries, memory,
   episodes, living threads, scenario, and recent-message context.
5. Build a compact qualitative relationship plan and private response plan,
   including the desired effect, evidence focus, truth posture, and ending.
6. Resolve the conversation task through the validated capability registry,
   apply the route's safest full/compact profile, input budget, and output
   reserve, acquire the PostgreSQL-backed user generation lease, and atomically
   reserve configured daily request/input/output capacity before each real
   external provider attempt.
7. For SSE, emit `message_start`, hold and validate a short first fragment,
   emit screened `token` events, then `message_done`; one recoverable quality
   defect can regenerate before the bad fragment is emitted.
8. Validate safety, truth, personality, repetition, tone, question policy, and
   length before persisting the completed assistant message exactly once.
9. Record idempotent deterministic relationship evidence and its exact
   reversible emotional/read-model effect; routine turns make no relationship
   progress, while adult turns may record only isolated boundary evidence.
10. Create a durable post-chat job and expose a pending continuity receipt on
    the completed assistant message.
11. For an eligible turn, request a bounded structured cognition report, reject
    claims without exact source evidence, and let backend rules classify value,
    sensitivity, emotional meaning, entities, correction, and retention before
    committing scoped memory, a source-linked moment, and bounded relationship
    evidence with confidence/significance.
12. Finish living-thread and proactive work, then settle the receipt with only
    changes that actually committed.

A failed or cancelled generation keeps the accepted user message retryable and
stores no partial assistant message. A pre-output context overflow gets one
compact retry. A weak primary response gets one repair attempt, routed to the
configured fallback when available; persistent defects fail retryably. Reroll
and latest-turn edit use the same orchestration and safety path. Enforced
capacity exhaustion returns a private provider-neutral `429`/terminal SSE error
with bounded retry timing; it never invents provider output.

## Prompt and cognition boundary

Prompt assembly compiles typed state into bounded natural-language modules. It
does not dump raw JSON, relationship meters, diagnostics, or hidden reasoning.
The current user message remains last.

A private context manifest may record selected IDs, types, categorical posture,
prompt version/size, and generation metadata on the source turn. It never stores
raw prompt text or copied state prose and is exposed only through a validated,
owner-scoped Debug response.

Structured cognition is a proposal boundary, not model-owned state. The provider
must return the strict schema with exact evidence quotes. Backend checks verify
source substrings, named/numeric anchors, lexical support, and polarity before
claim identity, confidence, correction, conflict, scope, or lifecycle can
change. Invalid/unavailable structured output degrades to the existing
deterministic extraction path without failing the already-persisted reply.
PostgreSQL then owns evidence history, recurrence, replacement links, entity
links, lifecycle state, and retrieval eligibility.

Details are in [COMPANION_SYSTEMS.md](COMPANION_SYSTEMS.md).

## Privacy flow

Privacy is captured when a turn is accepted. Conversation-private and one-turn
private messages remain in owned history but are excluded from future normal
prompt history, memory extraction, recall updates, episodic journals,
living-thread creation/reference updates, relationship changes, and proactive
context.

Eligible adult continuity, when explicitly enabled, uses separate semantic and
episodic scopes. Normal prompts, archives, relationship progression, living
threads, and proactive work cannot read that scope.

Controlled privacy/scenario system events can appear in the transcript. Prompt
assembly converts recognized events into fixed summaries and never treats stored
system-event prose as instructions.

## Background work

APScheduler is a wake-up mechanism. `scheduled_jobs` rows are execution
envelopes; proactive evidence, scoring, and lifecycle live in
`proactive_candidates` and `proactive_candidate_events`. Job claims, retry
counts, unique dedupe keys, expiry, cancellation, and results live in
PostgreSQL. Workers use row locking and a transaction-scoped advisory lock to
avoid overlapping batches, and locks abandoned for 15 minutes are reclaimed.

The proactive flow is:

1. post-chat work identifies an exact general-scope journal, living thread, or
   relationship milestone;
2. an owner-scoped idempotency key creates at most one candidate for that source
   version;
3. a single `proactive_delivery` envelope stores only IDs and safe scheduling
   metadata;
4. the worker locks and revalidates the candidate, source, current
   conversation, controls, timing, relationship posture, cooldown/cap, and
   relevance score before requesting prose;
   free-tier admission defers the job to the next UTC window before prose when
   protected capacity is constrained;
5. generation and message persistence occur in the same transaction, followed
   by `generated` and `delivered` lifecycle events;
6. inbox/conversation reads, dismissals, replies, deletion, expiry, opt-out, and
   terminal failures append their own lifecycle transition.

`memory_maintenance` is a bounded per-companion lifecycle pass. It consolidates
exact non-conflicting duplicates, backfills conservative entity links, and
applies retention-aware decay. Job payloads expose only reviewed,
consolidated, and faded counts, never memory prose.

Cloud Run can scale to zero and may suspend CPU outside requests. Proactive jobs
therefore catch up when an instance becomes active; the current deployment does
not guarantee precise wall-clock delivery.

## Provider abstraction

The typed interfaces normalize completed generations, streamed events, bounded
strict-schema generations, usage, failures, and embeddings without a vendor SDK
leaking into product services. The current embedding adapter is the built-in
deterministic local feature encoder; enabling a remote embedding service
requires a separately reviewed adapter and configuration change.

The app-owned capability registry records each configured target's context and
output limits, prompt variant, streaming and structured-output support and
reliability, latency/quota tier, safety posture, and task strengths. Validated
routes exist for conversation, planning, memory, summarization, classification,
and repair. Deterministic backend planning/classification do not spend a model
call merely because a route exists.

Each task route may contain a primary and up to four ordered fallbacks. Prompt
assembly uses the smallest context profile that could serve the route. Transient
failures receive bounded exponential backoff; authentication, outage, rate
limit, quota, timeout, malformed/empty output, context overflow, model
unavailability, and refusal are normalized before bounded fallback. A route
never switches providers after streamed prose has reached the client.

Shared provider runtimes bound queued concurrency and open a cooldown circuit
after repeated availability failures. Health calls still probe the adapter and
return only a public safe readiness/circuit subset, never usage or quota state.
Completed and failed turns keep bounded task, policy, attempt, retry, fallback,
latency, token-usage, and quality metadata without prompt or response prose.

- `mock`: deterministic, external-call-free development and test provider
- `groq`: active production provider using backend-only OpenAI-compatible HTTP
- `ollama`: optional HTTP adapter for local/self-hosted experimentation

Automated tests mock live-provider HTTP. A real Groq smoke test is opt-in.

## Free-tier inference governor

The governor is disabled by default for backward compatibility and can run in
`observe_only` or `enforced` mode. PostgreSQL is authoritative across Cloud Run
instances and restarts:

- UTC-day buckets track safe global, user, and task request/token totals plus
  suppression and recovery counts;
- a row is reserved before every real external provider attempt, including
  retries and fallbacks, then reconciled to normalized usage; missing usage
  retains the conservative estimate;
- expiring operation rows serialize per-user daily interactive turns and
  concurrent complete/SSE/reroll/retry/edit generation;
- a shared advisory lock makes admission and counter changes atomic;
- stale reservations/leases become abandoned after a bounded TTL, retain their
  conservative daily charge, and age out after bounded retention.

Capacity is hierarchical: proactive prose preserves memory, repair, and
interactive reserves; memory preserves repair and interactive reserves; repair
preserves interactive capacity; conversation may use the configured hard
ceiling. Safe normalized Groq remaining/reset/retry signals may tighten
admission, but application ceilings remain authoritative. Optional safe quality
repair may return the already accepted initial reply; hard response validation
is never skipped. Post-turn cognition degrades to deterministic extraction, and
proactive work defers before generation.

## Deployment boundary

The frontend and backend have independent build roots and external hosting
triggers:

- Cloudflare Pages: `apps/web` -> `npm run build` -> `out`
- Cloud Run: `apps/api` -> `Dockerfile` -> port `8080`

GitHub Actions runs repository validation, but the hosting integrations decide
when deployment happens. A Cloudflare branch preview is not a separate backend
or database and must not be treated as staging.

See [OPERATIONS.md](OPERATIONS.md) for release and deployment controls.

## Portability

The provider interface and standard PostgreSQL schema are intentional migration
seams. Portability does not justify building duplicate infrastructure today.
Any future host/provider change must preserve API, ownership, privacy, migration,
and backup contracts before production is moved.
