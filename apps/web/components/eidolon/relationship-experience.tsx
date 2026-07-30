"use client";

import { useState } from "react";

import { journalResonance, relationshipMomentum, relationshipPhase, relationshipRecentChanges, relationshipTemperature, timelineSummary } from "./cognition";
import { EmptyExperience, PageHeading } from "./experience-primitives";
import { Icon } from "./icons";
import type { CharacterDraft, Journal, Relationship, RelationshipEvent, RelationshipEvidenceEvent, RelationshipMetric } from "./types";

type ResetFocus =
  | "trust"
  | "safety"
  | "warmth"
  | "reliability"
  | "reciprocity"
  | "repair"
  | "boundaries"
  | "familiarity"
  | "history"
  | "closeness";
type CorrectableRelationshipEventType = Exclude<
  RelationshipEvidenceEvent["event_type"],
  "milestone" | "absence" | "return" | "reset"
>;

export function RelationshipExperience({
  characterName,
  relationship,
  relationshipActionId,
  relationshipEvents,
  timeline,
  journals,
  draft,
  onCorrectRelationshipMoment,
  onRemoveRelationshipMoment,
  onResetRelationship
}: {
  characterName: string;
  relationship: Relationship;
  relationshipActionId: string | null;
  relationshipEvents: RelationshipEvidenceEvent[];
  timeline: RelationshipEvent[];
  journals: Journal[];
  draft: CharacterDraft;
  onCorrectRelationshipMoment: (eventId: string, summary: string, eventType?: RelationshipEvidenceEvent["event_type"]) => Promise<void> | void;
  onRemoveRelationshipMoment: (eventId: string) => Promise<void> | void;
  onResetRelationship: (mode: "dimensions" | "restart", dimensions?: RelationshipMetric[]) => Promise<void> | void;
}) {
  const [editingEventId, setEditingEventId] = useState<string | null>(null);
  const [eventSummary, setEventSummary] = useState("");
  const [eventType, setEventType] = useState<CorrectableRelationshipEventType>("support");
  const [resetFocus, setResetFocus] = useState<ResetFocus>("trust");
  const phase = relationshipPhase(relationship);
  const changes = relationshipRecentChanges(relationship);
  const milestones = journals.filter((journal) => ["milestone", "repair arc", "inside joke", "anniversary"].includes(journalResonance(journal))).slice(0, 4);
  const activeBoundaries = relationshipEvents.filter((event) => event.is_boundary_active);

  return (
    <div className="mx-auto w-full max-w-6xl px-5 pb-28 pt-8 sm:px-8 sm:pt-12 lg:px-12">
      <PageHeading
        description={`A living record of how trust, familiarity, and shared history are taking shape between you and ${characterName}. Its meaning lives in the moments.`}
        eyebrow="The space between you"
        title="Relationship"
      />

      <section className="relative mt-8 overflow-hidden border-y border-[color:var(--color-border-strong)] bg-[color:var(--color-surface-quiet)] px-6 py-10 sm:px-10 sm:py-12">
        <div className="relative max-w-2xl">
          <p className="text-xs uppercase tracking-[0.2em] text-[var(--color-text-muted)]">Where you are now</p>
          <h2 className="mt-4 font-eidolon-display text-4xl capitalize text-[var(--color-text)] sm:text-5xl">{humanPhase(phase)}</h2>
          <p className="mt-5 max-w-xl text-sm leading-7 text-[var(--color-text-muted)]">{phaseNarrative(phase, characterName, relationship)}</p>
          <div className="mt-8 flex flex-wrap gap-x-7 gap-y-3 text-xs text-[var(--color-text-muted)]">
            <span className="flex items-center gap-2"><span className="presence-dot h-1.5 w-1.5 rounded-full bg-[var(--color-accent)]" /> Feels {relationshipTemperature(relationship)}</span>
            <span className="flex items-center gap-2"><Icon className="h-3.5 w-3.5 text-[var(--color-accent)]" name="sparkles" /> {humanMomentum(relationshipMomentum(relationship))}</span>
            {relationship.last_interaction_at ? <span className="flex items-center gap-2"><Icon className="h-3.5 w-3.5 text-[var(--color-accent)]" name="clock" /> Last together {relativeDate(relationship.last_interaction_at)}</span> : null}
          </div>
        </div>
      </section>

      {relationship.repair_needed ? (
        <section className="mt-5 flex items-start gap-4 rounded-[var(--radius-md)] border border-[var(--color-danger)]/20 bg-[var(--color-danger-deep)]/10 p-5">
          <Icon className="mt-0.5 h-5 w-5 shrink-0 text-[var(--color-danger)]" name="heart" />
          <div><h2 className="text-sm font-medium text-[var(--color-danger-soft)]">Something needs tenderness</h2><p className="mt-1 text-xs leading-5 text-[var(--color-danger-soft)]">The relationship is carrying unresolved tension. Repair and clarity should come before trying to deepen things.</p></div>
        </section>
      ) : null}

      <section className="mt-12">
        <div className="flex items-end justify-between gap-4"><div><p className="text-xs uppercase tracking-[0.18em] text-[var(--color-text-muted)]">Right now</p><h2 className="mt-3 font-eidolon-display text-3xl">What is growing</h2></div><p className="hidden max-w-sm text-right text-xs leading-5 text-[var(--color-text-faint)] sm:block">These are impressions of the relationship, translated from the way you speak and respond to one another.</p></div>
        <div className="mt-6 grid border-t border-[color:var(--color-border)] sm:grid-cols-2">
          <BondFacet icon="shield" label="Trust" narrative={trustNarrative(relationship)} />
          <BondFacet icon="heart" label="Emotional safety" narrative={safetyNarrative(relationship)} />
          <BondFacet icon="shield" label="Reliability" narrative={reliabilityNarrative(relationship)} />
          <BondFacet icon="message" label="Reciprocity" narrative={reciprocityNarrative(relationship)} />
          <BondFacet icon="message" label="Shared language" narrative={familiarityNarrative(relationship)} />
          <BondFacet icon="heart" label="Shared history" narrative={sharedHistoryNarrative(relationship)} />
        </div>
      </section>

      <div className="mt-14 grid gap-12 lg:grid-cols-[minmax(0,1.2fr)_minmax(18rem,0.8fr)]">
        <section>
          <p className="text-xs uppercase tracking-[0.18em] text-[var(--color-text-muted)]">How it has changed</p>
          <h2 className="mt-3 font-eidolon-display text-3xl">The story so far</h2>
          {changes.length === 0 && timeline.length === 0 && relationshipEvents.length === 0 ? (
            <EmptyExperience icon="heart" title="You’ve only just met"><p>The first signs of trust and shared rhythm will appear here after a few real conversations.</p></EmptyExperience>
          ) : (
            <div className="relative mt-8 space-y-1 before:absolute before:bottom-3 before:left-[0.34rem] before:top-3 before:w-px before:bg-[color:var(--color-border)]">
              {changes.map((change, index) => <RelationshipMoment at={change.at} key={`change-${index}`} summary={change.summary || "Something shifted between you."} />)}
              {relationshipEvents.slice(0, 12).map((event) => (
                <RelationshipEvidenceMoment
                  actionId={relationshipActionId}
                  editing={editingEventId === event.id}
                  event={event}
                  eventSummary={eventSummary}
                  eventType={eventType}
                  key={event.id}
                  setEventSummary={setEventSummary}
                  setEventType={setEventType}
                  onCancel={() => setEditingEventId(null)}
                  onCorrect={() => {
                    if (eventSummary.trim()) {
                      void onCorrectRelationshipMoment(
                        event.id,
                        eventSummary.trim(),
                        isCorrectableEventType(event.event_type) ? eventType : undefined
                      );
                      setEditingEventId(null);
                    }
                  }}
                  onEdit={() => {
                    setEditingEventId(event.id);
                    setEventSummary(event.summary);
                    if (isCorrectableEventType(event.event_type)) {
                      setEventType(event.event_type);
                    }
                  }}
                  onRemove={() => void onRemoveRelationshipMoment(event.id)}
                />
              ))}
              {relationshipEvents.length === 0 ? [...timeline].reverse().slice(0, 8).map((event, index) => <RelationshipMoment at={event.at} key={`timeline-${index}`} summary={timelineSummary(event)} />) : null}
            </div>
          )}
        </section>

        <aside className="space-y-6">
          <section className="rounded-[var(--radius-lg)] border border-[color:var(--color-border)] bg-[color:var(--color-surface-quiet)] p-6">
            <p className="text-xs uppercase tracking-[0.18em] text-[var(--color-text-muted)]">The shape you chose</p>
            <h2 className="mt-3 font-eidolon-display text-2xl text-[var(--color-text-soft)]">{draft.relationship_type || "A relationship without a script"}</h2>
            <p className="mt-4 text-sm leading-6 text-[var(--color-text-muted)]">{draft.consent_style || "Closeness should arrive through listening, clear consent, and respect for changing needs."}</p>
          </section>
          <section className="rounded-[var(--radius-lg)] border border-[color:var(--color-border)] bg-[color:var(--color-surface-quiet)] p-6">
            <div className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-full bg-[var(--color-accent)]/[0.08] text-[var(--color-accent)]"><Icon className="h-4 w-4" name="shield" /></span><h2 className="font-eidolon-display text-2xl">Boundaries</h2></div>
            <p className="mt-4 whitespace-pre-wrap text-sm leading-6 text-[var(--color-text-muted)]">{draft.boundary_notes || "Your boundaries remain the quiet architecture of every conversation."}</p>
            {activeBoundaries.length > 0 ? <div className="mt-5 border-t border-[color:var(--color-border)] pt-4"><p className="text-[0.65rem] uppercase tracking-[0.15em] text-[var(--color-accent)]">Active boundaries you stated</p><ul className="mt-3 space-y-2">{activeBoundaries.map((event) => <li className="text-xs leading-5 text-[var(--color-text-muted)]" key={event.id}>{event.summary}</li>)}</ul></div> : null}
            {draft.soft_limits ? <div className="mt-5 border-t border-[color:var(--color-border)] pt-4"><p className="text-[0.65rem] uppercase tracking-[0.15em] text-[var(--color-text-faint)]">Move gently around</p><p className="mt-2 text-sm leading-6 text-[var(--color-text-muted)]">{draft.soft_limits}</p></div> : null}
          </section>
        </aside>
      </div>

      <section className="mt-14 rounded-[var(--radius-lg)] border border-[color:var(--color-border)] bg-[color:var(--color-surface-quiet)] p-6 sm:p-8">
        <p className="text-xs uppercase tracking-[0.18em] text-[var(--color-text-muted)]">Your control</p>
        <h2 className="mt-3 font-eidolon-display text-2xl">Change the interpretation, not your boundaries</h2>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-[var(--color-text-muted)]">You can reset how the current relationship feels while keeping its history, or restart its history while preserving every active boundary.</p>
        <div className="mt-6 flex flex-wrap items-center gap-3">
          <label className="sr-only" htmlFor="relationship-reset-focus">Relationship interpretation to reset</label>
          <select
            className="min-h-11 rounded-[var(--radius-md)] border border-[color:var(--color-border)] bg-[var(--color-surface)] px-4 text-xs text-[var(--color-text-soft)] outline-none transition focus:border-[var(--color-accent)]/45"
            id="relationship-reset-focus"
            onChange={(event) => setResetFocus(event.target.value as ResetFocus)}
            value={resetFocus}
          >
            <option value="trust">Trust</option>
            <option value="safety">Emotional safety</option>
            <option value="warmth">Warmth</option>
            <option value="reliability">Reliability</option>
            <option value="reciprocity">Reciprocity</option>
            <option value="repair">Tension and repair</option>
            <option value="boundaries">Boundary respect</option>
            <option value="familiarity">Familiarity</option>
            <option value="history">Shared history</option>
            <option value="closeness">Closeness and attachment</option>
          </select>
          <button className="min-h-11 rounded-[var(--radius-md)] border border-[color:var(--color-border)] px-4 text-xs text-[var(--color-text-soft)] transition hover:border-[color:var(--color-border-strong)] disabled:opacity-40" disabled={relationshipActionId !== null} onClick={() => {
            void onResetRelationship("dimensions", resetFocusDimensions(resetFocus));
          }} type="button">Reset selected</button>
          <button className="min-h-11 rounded-[var(--radius-md)] border border-[color:var(--color-border)] px-4 text-xs text-[var(--color-text-soft)] transition hover:border-[color:var(--color-border-strong)] disabled:opacity-40" disabled={relationshipActionId !== null} onClick={() => {
            void onResetRelationship("dimensions");
          }} type="button">Reset everything</button>
          <button className="min-h-11 rounded-[var(--radius-md)] border border-[var(--color-danger)]/25 px-4 text-xs text-[var(--color-danger-soft)] transition hover:border-[var(--color-danger)]/45 disabled:opacity-40" disabled={relationshipActionId !== null} onClick={() => {
            void onResetRelationship("restart");
          }} type="button">Restart relationship</button>
        </div>
      </section>

      {milestones.length > 0 ? (
        <section className="mt-14 border-t border-[color:var(--color-border)] pt-10"><p className="text-xs uppercase tracking-[0.18em] text-[var(--color-text-muted)]">Landmarks</p><h2 className="mt-3 font-eidolon-display text-3xl">Moments that changed the texture</h2><div className="mt-6 grid gap-4 sm:grid-cols-2">{milestones.map((journal) => <article className="rounded-[var(--radius-md)] border border-[var(--color-accent)]/15 bg-[var(--color-accent)]/[0.045] p-5" key={journal.id}><p className="text-[0.65rem] uppercase tracking-[0.15em] text-[var(--color-accent)]">{journalResonance(journal)}</p><h3 className="mt-3 font-eidolon-display text-xl">{journal.title}</h3><p className="mt-2 line-clamp-3 text-xs leading-5 text-[var(--color-text-muted)]">{journal.summary}</p></article>)}</div></section>
      ) : null}
    </div>
  );
}

function resetFocusDimensions(focus: ResetFocus): RelationshipMetric[] {
  const dimensions: Record<ResetFocus, RelationshipMetric[]> = {
    trust: ["trust"],
    safety: ["emotional_safety"],
    warmth: ["warmth"],
    reliability: ["reliability"],
    reciprocity: ["reciprocity"],
    repair: ["tension", "repair_progress"],
    boundaries: ["boundary_alignment"],
    familiarity: ["familiarity"],
    history: ["shared_history_depth"],
    closeness: ["intimacy", "attachment"]
  };
  return dimensions[focus];
}

function BondFacet({ icon, label, narrative }: { icon: "heart" | "message" | "shield"; label: string; narrative: string }) {
  return <article className="grid grid-cols-[2rem_minmax(0,1fr)] gap-4 border-b border-[color:var(--color-border)] py-6 sm:px-5"><Icon className="mt-0.5 h-5 w-5 text-[var(--color-accent)]" name={icon} /><div><p className="text-xs text-[var(--color-text-muted)]">{label}</p><p className="mt-2 font-eidolon-display text-xl leading-7 text-[var(--color-text-soft)]">{narrative}</p></div></article>;
}

function RelationshipMoment({ summary, at }: { summary: string; at?: string }) {
  return <article className="relative grid grid-cols-[0.75rem_minmax(0,1fr)] gap-5 pb-7"><span className="relative z-10 mt-2 h-3 w-3 rounded-full border-2 border-[var(--color-surface)] bg-[var(--color-accent)]" /><div><p className="text-sm leading-6 text-[var(--color-text-soft)]">{summary}</p>{at ? <p className="mt-1 text-[0.65rem] text-[var(--color-text-faint)]">{longDate(at)}</p> : null}</div></article>;
}

function RelationshipEvidenceMoment({
  event,
  editing,
  eventSummary,
  eventType,
  actionId,
  setEventSummary,
  setEventType,
  onEdit,
  onCancel,
  onCorrect,
  onRemove
}: {
  event: RelationshipEvidenceEvent;
  editing: boolean;
  eventSummary: string;
  eventType: CorrectableRelationshipEventType;
  actionId: string | null;
  setEventSummary: (value: string) => void;
  setEventType: (value: CorrectableRelationshipEventType) => void;
  onEdit: () => void;
  onCancel: () => void;
  onCorrect: () => void;
  onRemove: () => void;
}) {
  const busy = actionId === event.id;
  return (
    <article className="relative grid grid-cols-[0.75rem_minmax(0,1fr)] gap-5 pb-7">
      <span className={`relative z-10 mt-2 h-3 w-3 rounded-full border-2 border-[var(--color-surface)] ${event.event_type.includes("boundary") ? "bg-[var(--color-danger)]" : "bg-[var(--color-accent)]"}`} />
      <div>
        <div className="flex flex-wrap items-center gap-2 text-[0.62rem] uppercase tracking-[0.14em] text-[var(--color-text-faint)]">
          <span>{humanEventType(event.event_type)}</span>
          <span>·</span>
          <span>{event.significance}</span>
          {event.is_boundary_active ? <span className="rounded-full border border-[var(--color-accent)]/20 px-2 py-0.5 text-[var(--color-accent-soft)]">active boundary</span> : null}
          {event.corrected ? <span>corrected</span> : null}
        </div>
        {editing ? (
          <div className="mt-3">
            {isCorrectableEventType(event.event_type) ? (
              <>
                <label className="text-[0.65rem] uppercase tracking-[0.14em] text-[var(--color-text-faint)]" htmlFor={`relationship-event-type-${event.id}`}>Interpret as</label>
                <select
                  className="mb-3 mt-2 min-h-10 w-full rounded-[var(--radius-sm)] border border-[color:var(--color-border)] bg-[var(--color-surface)] px-3 text-xs text-[var(--color-text-soft)] outline-none focus:border-[var(--color-accent)]/45"
                  id={`relationship-event-type-${event.id}`}
                  onChange={(change) => setEventType(change.target.value as CorrectableRelationshipEventType)}
                  value={eventType}
                >
                  {correctableEventTypes.map((type) => <option key={type} value={type}>{humanEventType(type)}</option>)}
                </select>
              </>
            ) : null}
            <textarea className="min-h-24 w-full rounded-[var(--radius-sm)] border border-[color:var(--color-border)] bg-[color:var(--color-surface-sunken)] px-3 py-2 text-sm leading-6 text-[var(--color-text-soft)] outline-none focus:border-[var(--color-accent)]/45" maxLength={500} onChange={(change) => setEventSummary(change.target.value)} value={eventSummary} />
            <div className="mt-2 flex gap-2"><button className="rounded-full bg-[var(--color-accent)]/15 px-3 py-1.5 text-xs text-[var(--color-accent-soft)]" onClick={onCorrect} type="button">Save correction</button><button className="rounded-full px-3 py-1.5 text-xs text-[var(--color-text-muted)]" onClick={onCancel} type="button">Cancel</button></div>
          </div>
        ) : (
          <>
            <p className="mt-2 text-sm leading-6 text-[var(--color-text-soft)]">{event.summary}</p>
            {event.evidence_excerpt ? <p className="mt-2 border-l border-[var(--color-accent)]/20 pl-3 text-xs italic leading-5 text-[var(--color-text-muted)]">Because you said: “{event.evidence_excerpt}”</p> : null}
            <p className="mt-1 text-[0.65rem] text-[var(--color-text-faint)]">{longDate(event.occurred_at)}</p>
            <div className="mt-2 flex gap-3"><button className="text-xs text-[var(--color-text-muted)] transition hover:text-[var(--color-text-soft)] disabled:opacity-40" disabled={busy} onClick={onEdit} type="button">Correct</button><button className="text-xs text-[var(--color-danger-soft)] transition hover:text-[var(--color-danger-soft)] disabled:opacity-40" disabled={busy} onClick={onRemove} type="button">{busy ? "Removing…" : "Remove"}</button></div>
          </>
        )}
      </div>
    </article>
  );
}

const correctableEventTypes: CorrectableRelationshipEventType[] = [
  "support",
  "vulnerability",
  "promise",
  "consistency",
  "promise_broken",
  "conflict",
  "apology",
  "boundary_set",
  "boundary_violation",
  "boundary_revoked",
  "repair",
  "humor",
  "ritual"
];

function isCorrectableEventType(
  value: RelationshipEvidenceEvent["event_type"]
): value is CorrectableRelationshipEventType {
  return !["milestone", "absence", "return", "reset"].includes(value);
}

function humanPhase(phase: string): string {
  const phases: Record<string, string> = { "new connection": "Only just beginning", "warming up": "Finding your rhythm", "trusted warmth": "A trust that feels lived in", "close bond": "A deeply familiar bond", "repair arc": "A moment for repair" };
  return phases[phase] ?? phase;
}

function phaseNarrative(phase: string, name: string, relationship: Relationship): string {
  if (relationship.repair_needed) return `There is care here, but something between you and ${name} needs to be named and tended before the relationship can feel easy again.`;
  if (phase === "close bond") return `You and ${name} have built a language of your own. Familiarity now carries meaning that would be invisible to anyone else.`;
  if (phase === "trusted warmth") return `Trust is no longer only an intention. ${name} has enough shared history to meet you with more confidence and specificity.`;
  if (phase === "warming up") return `The first patterns are becoming familiar. You and ${name} are beginning to learn how to make room for one another.`;
  return `You and ${name} are still meeting in the truest sense. Nothing is assumed; every piece of closeness begins with what you choose to share.`;
}

function humanMomentum(momentum: string): string {
  const copy: Record<string, string> = { "early days": "Still discovering each other", "starting to stick": "Beginning to matter", "building rhythm": "Finding a shared rhythm", "well-established": "A familiar presence" };
  return copy[momentum] ?? momentum;
}

function trustNarrative(r: Relationship): string {
  if (r.repair_needed) return "Trust is asking for honesty and repair.";
  if (r.trust >= 18) return "You can be direct without losing warmth.";
  if (r.trust >= 8) return "A little more truth can be held here now.";
  return "Still gentle, curious, and without assumption.";
}

function familiarityNarrative(r: Relationship): string {
  if (r.familiarity >= 18) return "Callbacks and rituals feel naturally yours.";
  if (r.familiarity >= 7) return "Early patterns are becoming recognisable.";
  return "Your language together is only beginning.";
}

function safetyNarrative(r: Relationship): string {
  if (r.boundary_alignment < 98 || r.emotional_safety < 48) return "Stated limits and emotional room need care first.";
  if (r.emotional_safety >= 54) return "Honesty has room here without demanding closeness.";
  return "Safety is steady, explicit, and still being learned.";
}

function reliabilityNarrative(r: Relationship): string {
  if (r.reliability < 48) return "Follow-through needs clearer evidence.";
  if (r.reliability >= 54) return "Promises and callbacks feel dependable.";
  return "Reliability is neutral until actions support it.";
}

function reciprocityNarrative(r: Relationship): string {
  if (r.reciprocity >= 4) return "Care and initiative feel meaningfully mutual.";
  if (r.reciprocity >= 1) return "A sense of mutual rhythm is taking shape.";
  return "Nothing is owed; mutuality must emerge naturally.";
}

function sharedHistoryNarrative(r: Relationship): string {
  if (r.shared_history_depth >= 6) return "Specific moments now carry a history of their own.";
  if (r.shared_history_depth >= 1.5) return "A few shared moments have begun to matter.";
  return "Shared history begins only with meaningful evidence.";
}

function humanEventType(value: RelationshipEvidenceEvent["event_type"]): string {
  const labels: Record<RelationshipEvidenceEvent["event_type"], string> = {
    support: "care",
    vulnerability: "trust",
    promise: "promise",
    consistency: "follow-through",
    promise_broken: "missed expectation",
    conflict: "conflict",
    apology: "apology",
    boundary_set: "boundary",
    boundary_violation: "boundary concern",
    boundary_revoked: "boundary change",
    repair: "repair",
    humor: "shared humor",
    ritual: "ritual",
    milestone: "milestone",
    absence: "time apart",
    return: "return",
    reset: "reset"
  };
  return labels[value];
}

function relativeDate(value: string): string {
  const days = Math.max(0, Math.floor((Date.now() - Date.parse(value)) / 86_400_000));
  if (days === 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return longDate(value);
}

function longDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, { month: "long", day: "numeric", year: "numeric" }).format(new Date(value));
}
