# Companion Systems

## Rule

The companion pipeline turns backend-owned state into prose. The model is never
the source of truth for identity, memory, relationship progression, privacy,
safety, or scheduled work.

## Turn orchestration

Every completed chat, streamed chat, reroll, and latest-turn edit follows the
same high-level path:

1. validate owner, thread, message, privacy, content mode, and hard boundaries,
2. infer bounded intent, mixed emotion, tone, subtext, conversational stakes,
   humour/sarcasm, time gap, and relevant unresolved context,
3. retrieve the smallest relevant set of eligible memory, episodes, living
   threads, relationship state, Shared Scene, and recent messages,
4. project qualitative emotional posture,
5. choose a private response strategy, desired effect, evidence focus,
   truth/uncertainty posture, question policy, target length, rhythm, opening,
   ending, callback posture, and optional initiative,
6. resolve the conversation task through the capability registry, compile the
   modular prompt for the route's safest shared profile, and call the bounded
   ordered route,
7. screen streamed and completed output for safety, truthfulness, private
   context, repetition, clichés, tone, personality, and length; make at most one
   evidence-preserving repair generation when the defect is recoverable,
8. persist the completed reply exactly once,
9. update the immediate deterministic relationship effect and queue durable
   post-chat work,
10. selectively analyze the completed turn with a strict structured schema,
    ground every proposed fact/moment against exact source evidence, and commit
    only backend-approved continuity,
11. settle a visible receipt with only changes that actually occurred.

The private response plan is concise generation direction, not a chain-of-thought
transcript. It must never be narrated in chat.

## Prompt assembly

`apps/api/app/services/prompt.py` is the central renderer. Its current version is
`companion_intelligence_v11`.

Modules are ordered from durable instructions toward the immediate request:

1. platform and hard safety boundaries,
2. companion identity,
3. companion voice,
4. relating style and authored limits,
5. qualitative relationship/emotional continuity,
6. current-turn perception,
7. concise user facts,
8. selected semantic memory,
9. selected episodes and callbacks,
10. first-class living promises, plans, rituals, repairs, and follow-ups,
11. private response direction,
12. bounded recent history,
13. current user message.

The current message stays last. Context-budget trimming removes older or
lower-priority context before safety, identity, response direction, or the
current turn. Required modules are compressed structurally rather than slicing
the rendered prompt blindly. Prompt assembly must not include secrets, raw JSON
dumps, embeddings, relationship meters, diagnostics, or private messages in a
later normal turn.

The provider capability profile bounds the input budget and chooses a `full` or
`compact` prompt. Groq and the deterministic mock use the full profile; the
optional Ollama path and a mixed-capability fallback chain use the compact
profile. A context overflow before output receives one compact-context retry.

## Model routing and resilience

Configuration names task targets as `provider:model` values instead of placing
model IDs in product services. Conversation and memory cognition use their
respective routes; repair may use a dedicated target or start with the next
available model after weak primary prose. Planning, safety classification, and
lightweight summarization remain deterministic where a provider call would add
latency or move backend-owned judgment into a model. Embeddings use the
normalized built-in local adapter.

Routes are bounded and deduplicated. They normalize adapter usage and errors,
retry only transient pre-output failures, honor bounded rate-limit delay,
fallback across classified failures, and never replace partial streamed prose.
Per-route concurrency, queue time, circuit threshold, and cooldown are validated
at startup. No intimate output is cached.

Every real external attempt crosses the persistent free-tier governor after the
route and task are known. Provider retries and fallbacks each reserve one
request with an estimated input/output allowance, then reconcile to normalized
usage when present. Groq response headers are reduced to optional remaining
request/token values and reset/retry timing; malformed or missing fields
disappear rather than leaking raw headers. Provider state can tighten admission
but cannot raise application-configured ceilings.

Daily reserves implement the product priority order: conversation, repair,
post-turn memory, then proactive prose. Optional non-safety repair is skipped
when its tier is constrained and the initial reply already passes hard checks.
Hard safety/truth failures still require repair or fail the turn retryably.

Safe generation metadata records task, routing policy, selected
provider/model, attempt outcomes, fallback use, provider retries, latency,
first-token latency, token usage, finish reason, and response-quality signals.
Failed retryable user turns retain the same bounded route history. Raw prompts,
message prose, provider bodies, exception text, credentials, endpoints, and
stack traces are excluded.

Recognized system events are converted from trusted metadata into fixed
conversation-event summaries. Stored system prose is never accepted as a prompt
instruction.

## Character soul

`soul_json` contains the typed authored identity and relating style. Legacy
description/personality/speech fields remain migration fallbacks.

The renderer compiles soul fields into stable identity, voice, and behavioural
rules rather than exposing the JSON structure. Worldview, temperament, humour,
boundaries, and speech rhythm remain recognizable while pacing and terms of
address adapt gradually. The companion may disagree, form a bounded opinion, or
take relevant initiative, but it must not force romance, assume unearned
intimacy, or contradict authored limits.

## Context manifests

Each real generation can attach a private manifest to its triggering user turn.
The allowlisted manifest records IDs, types, privacy labels, categorical
relationship/safety posture, provider, generation kind, prompt version/size, and
bounded response-plan categories.

It does not record prompt text, message prose, memory content, journal summaries,
profile prose, living-thread text, credentials, or provider response bodies.
Normal message schemas strip the private metadata; the owner-scoped conversation
Debug endpoint validates it before display.

## Memory layers

### Recent context

A bounded window of eligible messages provides immediate conversational
coherence. Private rows are excluded when a later turn is normal.

### Witnessed continuity

Production post-chat cognition is selective by default and resolves the
`memory` model task separately from conversation. Short, unsafe,
credential-like, private, preference-disabled, or otherwise low-signal turns do
not spend a provider call. Eligible turns send bounded recent context, the
completed exchange, and selected memory IDs through `generate_structured`.

The provider may propose at most three memory candidates, one episode,
allowlisted relationship evidence, and selected memory IDs visibly used in the
reply. It cannot write state. Every proposed memory needs an exact contiguous
quote from the current user line; episode evidence must be exact current-turn
text. Backend grounding rejects invented named/numeric anchors, insufficient
lexical support, polarity reversals, unknown types/signals, weak confidence, low
combined value, sensitive automatic capture, and transient claims. Candidates
score importance, confidence, novelty, future usefulness, stability, and
emotional meaning separately. Prefer no memory over an unsupported one.

Claim keys let repeated evidence reinforce a memory, explicit correction
language supersede it with evidence history, and ambiguous disagreement remain
an inspectable conflict. Grounded entity links connect people, places, dates,
projects, routines, and recurring topics. Retrieval facets enrich deterministic
embedding text without appearing as extra facts. A selected memory's recall/decay state changes only
when the grounded report says the completed reply actually used its ID.

The chat receipt is independent of reply streaming. It begins pending and then
quietly reports remembered/reinforced/corrected memory, a shared moment, or an
actual relationship shift. A malformed/unavailable cognition response degrades
to deterministic extraction and never retracts the completed reply.
Governor suppression is treated as the same truthful degradation: it commits
only deterministic changes that pass existing privacy and safety rules.

### Semantic memory

`memory_items` stores selective facts, preferences, people, events, promises,
themes, shared lore/moments, boundaries, inside jokes, and milestones.

Automatic extraction is evidence-grounded and conservative in production, with
the deterministic extractor retained for mock development, disabled cognition,
and structured-provider degradation. Both paths skip unsafe, blocked, private,
or preference-disabled candidates without copying rejected prose into job/debug
metadata. Explicit opt-out language and sensitive identifiers are automatic
hard stops; deliberate manual storage remains owner-controlled and visibly
classified.

Users can manually add a memory or remember an eligible user/assistant message.
Message capture preserves source linkage, is idempotent where appropriate, and
does not bypass privacy or adult-memory settings.

### Episodic memory

`episodic_journals` records source-linked generated moments and user-authored
notes. A grounded episode requires specific lasting shared-history value,
confidence, exact evidence, and exact source message IDs. Deterministic episodes
can carry bounded signals for repair, anniversaries, inside jokes, milestones,
shared moments/references, callbacks, or intentional open threads.

Manual notes have separate ownership metadata and are not overwritten by
automatic conversation refresh.

Semantic and episodic rows are scoped `general` or `adult`. Adult continuity is
off by default, requires every structural gate plus explicit storage opt-in, and
is considered only in an effective adult turn. Normal chat, relationship
progression, living threads, normal archives, and proactive notes read general
scope only. The user can erase all adult continuity without deleting transcript
messages.

### Living threads

`continuity_threads` separates unfinished intent from retrospective journal
summaries. Automatic capture uses deterministic explicit markers for follow-up
requests, promises, rituals, and grounded future plans; repair posture can label
an explicit follow-up as repair. It rejects ordinary conversation, closures,
credentials, blocked text, private turns, adult turns, and disabled learning.

Retrieval first requires current-topic overlap, then ranks only matching open
owned rows by conversation locality, salience, confidence, kind, and recency.
Prompt items preserve the user's exact bounded wording while instructing the
model not to invent completion or offline action. Explicit user closure can
resolve a sufficiently matching thread; companion output cannot. Manual
controls always provide resolve, reopen, and permanent deletion.

## Memory retrieval

Active retrieval combines:

- user and companion ownership
- forgotten-state exclusion
- deterministic keyword overlap
- local normalized 384-dimensional feature embeddings stored in pgvector
- vector-nearest and pinned/recent candidate cohorts
- recency, importance, confidence, future relevance, reinforcement, emotional
  compatibility, entity matches, pinning, retention tier, type value,
  contradiction state, sensitivity, and decay

The feature encoder is deterministic and dependency-free; it is not presented as
a neural semantic model. Missing/invalid legacy vectors are recomputed or fall
back to keyword/state scoring.

Retrieval requires keyword, entity, or sufficient vector relevance (except
active boundary evidence), then applies a score floor and a five-item reasoning
budget so important or pinned but unrelated rows do not become a fact dump.
Episode and living-thread selection likewise omit zero-overlap history. Prompt
evidence is compact, marks uncertainty or recurrence, and carries grounded
emotional meaning separately from the fact.
Sensitive manually stored rows require an explicit user-specific identifier
category or exact email/phone value in the current query before scoring, so
pinning and importance can never pull them into unrelated context.
The response contract prefers silence over a forced callback and forbids creepy
precision or mentioning memory merely to demonstrate recall.

Forgotten memory remains visible but cannot enter retrieval, prompts, recall
timestamps, or active conflicts. Restore/relearning revives the row. Permanent
deletion is a separate action.

Conflicting active memories retain uncertainty. Resolution keeps the selected
side active and supersedes opposing rows while preserving correction history.
Generated callbacks or shared
history claims must be supported by selected memory, episodes, or recent
conversation.

## Relationship and emotional continuity

One relationship row per user-companion pair is the bounded read model. A
separate owner-scoped event ledger supplies its evidence, audit history,
idempotency, source links, general/adult scope, corrections, milestone links,
and exact reversible effects.

Deterministic extraction and grounded post-turn cognition recognize meaningful
support, vulnerability, promises, consistency, broken expectations, conflict,
apology, boundary changes/violations, repair, humour, rituals, milestones,
absence, and return. Every structured proposal needs exact current-user
evidence plus confidence and significance. Backend transition rules ignore
routine politeness, message counts, roleplay-only events, assistant assumptions,
unknown types, low confidence, and duplicates.

Trust, emotional safety, warmth, reliability, reciprocity, tension, repair,
boundary alignment, familiarity, and shared-history depth change gradually and
reversibly. Conflict can increase care and reduce initiative without hostility;
apology starts a multi-evidence repair arc. Time softens immediate tension but
does not punish absence or erase durable foundations.

Before every production generation, selected state and active scoped boundaries
become a compact qualitative relationship plan: current posture, recent change,
unresolved tension, active boundary, familiarity posture, and initiative
posture. Prompt assembly sees that plan, never meters. Boundaries override mood,
conflict, closeness, and initiative immediately.

Milestones create linked semantic-memory, episodic-journal, and relationship
event rows. Source edit/delete, owner event removal, correction, dimension reset,
and restart update the read model without guessing. A selective reset detaches
only the chosen dimensions from prior event effects; restart retains explicit
boundaries. Adult events remain isolated from normal planning and progression.

Relationship behaviour must never produce guilt, punishment, jealousy,
exclusivity, dependency, scarcity, engagement rewards, threats, fabricated
crisis, obligation, or pressure to return.

## Scheduled jobs

APScheduler periodically calls the PostgreSQL worker. Supported work includes:

- `maintenance_noop`
- `memory_extract`
- `memory_maintenance`
- `chat_postprocess`
- `relationship_decay`
- `proactive_delivery`

Workers claim due rows with database locking. A transaction advisory lock also
prevents overlapping batches. Transient failures return to pending with capped
backoff; invalid/unsupported jobs fail terminally. Locks abandoned for 15
minutes are reclaimed after a process restart. Candidate and job idempotency
keys prevent a second envelope or message under concurrent scheduling. Exhausted
retries become a safe failed candidate/dead-letter state. Every transition
releases worker lock fields, and stored errors use safe bounded text.

Each eligible post-chat run ensures one future memory-maintenance row per
companion. Maintenance consolidates exact non-conflicting claims, reinforces the
keeper, backfills conservative entity links, and applies lifecycle decay.
Boundaries, milestones, pins, and sufficiently repeated high-confidence facts
are protected; transient low-value detail fades faster. No private prose is
copied into job results.

## Proactive notes

Post-chat work creates candidates only from exact eligible general-scope
evidence. Living threads cover follow-ups, promises, user reminders, routines,
and contextual suggestions; grounded journals cover callbacks and queued
thoughts; relationship timelines cover linked milestones. Returns after an
absence cancel superseded outbound work immediately and create a non-outbound
return lifecycle record. A timer alone creates nothing.

Each candidate stores:

- source class and stable source link, categorical rationale, and idempotency key
- candidate type, companion/reminder origin, confidence, urgency, and expiry
- sensitivity and delivery constraints
- relevance factors and score
- current lifecycle plus append-only transition events

The relevance decision runs before generation. It combines recency,
importance, emotional weight, unresolved status, user frequency preference,
routine fit, eligible local time, relationship posture, urgency, and recent
delivery frequency. It then enforces:

- companion and per-type preferences
- pause and muted feedback categories
- thread/message privacy
- sensitive automatic anchors, while retaining explicit user reminders only in
  the authenticated inbox behind a fixed generic preview
- whether the user returned or added newer context
- per-companion cooldown and local-day cap
- configured IANA timezone, target local time, and quiet hours
- current relationship posture
- active general-scope boundaries, with no-contact boundaries suppressing
  scheduling and delivery
- whether the exact source still exists, remains open/general, and is not stale
- candidate expiry
- a per-thread follow-up cooldown for living threads

Careful/repair posture suppresses pressure-prone milestone and delayed follow-up
notes. Active boundaries constrain generated wording; opt-out or a boundary
against proactive contact cancels every pending note immediately. A candidate
below its frequency-mode threshold is cancelled before a provider call.
Generic check-ins have no eligible evidence source and therefore never reach
generation.
If the free-tier governor cannot admit proactive prose while preserving higher
priority capacity, the durable job remains pending until the next UTC window;
it does not deliver local copy as if a provider had generated it.

After all guards pass, the provider receives a minimal SFW prompt containing
one screened anchor and qualitative posture, not raw history, private turns,
relationship scores, adult detail, or debug state. The prompt and output forbid
guilt, jealousy, dependency, urgency, or claims of waiting, watching, thinking,
working, or acting while the app was inactive. Malformed, oversized, blocked,
hidden-context, or unavailable provider output falls back to deterministic SFW
copy. Only safe provenance labels are stored.

Generation, message persistence, and candidate `generated`/`delivered`
transitions share one transaction. Conversation/inbox reads mark `opened`; the
next user turn marks `replied`; feedback marks `dismissed`; stale sources,
opt-out, new context, and policy decisions mark `cancelled`; expiry and terminal
worker failures remain distinct. This makes retries and process restarts
idempotent.

The in-app inbox exposes reminder versus companion origin, unread state, return
to chat, dismiss, irrelevant, and mute-similar controls. External notification
channels remain off. The separately stored preview is always generic companion
copy and never contains message, memory, adult, private, vulnerable, or
sensitive detail.

## Testing invariants

Automated coverage should preserve:

- the same orchestration across complete, SSE, reroll, retry, and edit paths
- exactly-once assistant persistence and no partial assistant on failure
- prompt order, budgets, privacy exclusion, and hidden-state non-disclosure
- natural mock text without provider/prompt/score narration
- mixed-feeling, negation, humour/sarcasm, correction, conflict, vulnerability,
  practical-advice, and long-session planning
- response specificity, verbosity, truthfulness, personality, latency,
  fallback, repetition, and one-shot repair behaviour
- selective memory, vector/entity fallback, contradiction uncertainty,
  reinforcement, supersession, consolidation, tier-aware decay, and forgetting
- exact-evidence grounding, polarity rejection, claim correction, provider
  degradation, and truthful continuity receipts
- general/adult scope isolation, gated manual adult writes, and scoped erasure
- opt-out/sensitivity rejection, evidence history, entity timelines, category
  erasure, retention modes, and prompt relevance limits
- explicit living-thread extraction, owner isolation, lifecycle, source cleanup,
  prompt selection, privacy exclusion, and proactive cooldown
- gradual relationship progression and reversible source effects
- job locking, retry caps, local-time deferral, cooldown, privacy, and anti-spam
- earned proactive anchors, safe fallback, and relationship-sensitive suppression
- owner-scoped, bounded Debug context without raw prompt/state prose
