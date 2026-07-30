"use client";

import type { ReactNode } from "react";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  STARTING_DISPOSITIONS,
  applyRelationshipDirection,
  applyStartingDisposition,
  finalizeProgressiveCharacterDraft,
  startingDispositionFromDraft,
  validateCharacterDraft
} from "./character-builder-model";
import {
  CompanionPortrait,
  EidolonWordmark,
  Feedback,
  IconButton,
  PrimaryButton,
  QuietButton,
  fieldClass
} from "./experience-primitives";
import { Icon } from "./icons";
import type { CharacterDraft } from "./types";

type OnboardingStep = "presence" | "relationship" | "opening";

const steps: OnboardingStep[] = ["presence", "relationship", "opening"];
const relationshipDirections = [
  {
    label: "A trusted confidant",
    detail: "Warmth and candour without assumed romance."
  },
  {
    label: "A slow-building romance",
    detail: "Romantic possibility, paced by earned trust and explicit consent."
  },
  {
    label: "A playful companion",
    detail: "Shared humour and curiosity with emotional steadiness underneath."
  },
  {
    label: "A grounding presence",
    detail: "Calm, direct company without becoming clinical or prescriptive."
  }
];
const themes = [
  { id: "ember", label: "Ember" },
  { id: "cedar", label: "Cedar" },
  { id: "rain", label: "Rain" },
  { id: "plum", label: "Plum" }
] as const;

export function OnboardingExperience({
  initialDraft,
  storageKey,
  userName,
  creatingAnother = false,
  onComplete,
  onClose
}: {
  initialDraft: CharacterDraft;
  storageKey: string;
  userName: string;
  creatingAnother?: boolean;
  onComplete: (draft: CharacterDraft) => Promise<{ ok: boolean; error?: string }>;
  onClose?: () => void;
}) {
  const [draft, setDraft] = useState<CharacterDraft>(initialDraft);
  const [step, setStep] = useState<OnboardingStep>("presence");
  const [draftHydrated, setDraftHydrated] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const stepIndex = steps.indexOf(step);
  const companionName = draft.name.trim() || "your companion";
  const firstName = userName.trim().split(/\s+/)[0] || "you";
  const canContinue = useMemo(() => stepReady(step, draft), [draft, step]);

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => {
      try {
        const value = window.sessionStorage.getItem(storageKey);
        if (value) {
          const parsed = JSON.parse(value) as unknown;
          if (isDraftSnapshot(parsed)) {
            setDraft(restoreCharacterDraft(initialDraft, parsed.draft));
            setStep(restoredOnboardingStep(parsed.step));
          }
        }
      } catch {
        // The mounted draft remains available if current-tab storage is unavailable.
      } finally {
        setDraftHydrated(true);
      }
    });
    return () => window.cancelAnimationFrame(frame);
  }, [initialDraft, storageKey]);

  useEffect(() => {
    if (!draftHydrated) return;
    try {
      window.sessionStorage.setItem(storageKey, JSON.stringify({ draft, step }));
    } catch {
      // The mounted draft remains available for this visit.
    }
  }, [draft, draftHydrated, step, storageKey]);

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    function keyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && onClose && !submitting) {
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = Array.from(
        dialogRef.current?.querySelectorAll<HTMLElement>(
          'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
        ) ?? []
      ).filter((element) => element.offsetParent !== null);
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (
        event.shiftKey &&
        (document.activeElement === first ||
          !dialogRef.current?.contains(document.activeElement))
      ) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    const frame = window.requestAnimationFrame(() => {
      dialogRef.current
        ?.querySelector<HTMLElement>("[data-onboarding-first]")
        ?.focus({ preventScroll: true });
    });
    document.addEventListener("keydown", keyDown);
    return () => {
      window.cancelAnimationFrame(frame);
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", keyDown);
      previouslyFocused?.focus();
    };
  }, [onClose, submitting]);

  function update<K extends keyof CharacterDraft>(
    field: K,
    value: CharacterDraft[K]
  ) {
    setDraft((current) => ({ ...current, [field]: value }));
    setError(null);
  }

  function next() {
    if (!canContinue) {
      setError(stepError(step));
      return;
    }
    const nextStep = steps[stepIndex + 1];
    if (!nextStep) return;
    setStep(nextStep);
    setError(null);
    dialogRef.current
      ?.querySelector<HTMLElement>("[data-onboarding-scroll]")
      ?.scrollTo({ top: 0, behavior: "auto" });
  }

  function back() {
    const previous = steps[stepIndex - 1];
    if (!previous) return;
    setStep(previous);
    setError(null);
  }

  async function finish() {
    if (submitting || !canContinue) return;
    const completedDraft = finalizeProgressiveCharacterDraft(draft);
    const errors = validateCharacterDraft(completedDraft, {
      requireAuthoredProfile: true
    });
    if (Object.keys(errors).length > 0) {
      setError(
        Object.values(errors)[0] ??
          "A required detail still needs your attention."
      );
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const result = await onComplete(completedDraft);
      if (!result.ok) {
        setError(result.error ?? "Your companion could not be saved just yet.");
        return;
      }
      try {
        window.sessionStorage.removeItem(storageKey);
      } catch {
        // The backend-owned companion is authoritative after a successful write.
      }
    } catch {
      setError(
        "Your companion could not be saved just yet. Everything you wrote is still here."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-[100] flex items-end justify-center bg-[color:var(--color-overlay)] sm:items-center sm:p-6">
      <div
        aria-labelledby="onboarding-title"
        aria-modal="true"
        className="relative flex h-[100dvh] w-full max-w-5xl overflow-hidden border-[color:var(--color-border)] bg-[color:var(--color-canvas)] shadow-veil sm:h-[min(88dvh,50rem)] sm:rounded-[var(--radius-lg)] sm:border"
        ref={dialogRef}
        role="dialog"
      >
        <aside className="hidden w-[18rem] shrink-0 border-r border-[color:var(--color-border)] bg-[color:var(--color-canvas-deep)] p-8 lg:flex lg:flex-col">
          <EidolonWordmark compact />
          <div className="my-auto">
            <CompanionPortrait
              name={companionName}
              size="large"
              theme={draft.visual_theme}
            />
            <p className="mt-7 font-eidolon-display text-3xl">
              {companionName}
            </p>
            <p className="mt-3 text-xs leading-5 text-[color:var(--color-text-muted)]">
              A code-native sigil takes shape from their name and atmosphere.
              It is an identity mark, never a generated avatar.
            </p>
          </div>
          <p className="text-xs leading-5 text-[color:var(--color-text-faint)]">
            Three short steps. Deeper identity, memory, privacy, proactive, and
            adult controls remain in Settings.
          </p>
        </aside>

        <section className="flex min-w-0 flex-1 flex-col">
          <header className="safe-area-header flex items-center justify-between gap-4 border-b border-[color:var(--color-border)] px-5 py-4 sm:px-8">
            <div className="flex min-w-0 items-center gap-3 lg:hidden">
              <CompanionPortrait
                decorative
                name={companionName}
                quiet
                size="small"
                theme={draft.visual_theme}
              />
              <span className="truncate font-eidolon-display text-lg">
                {companionName}
              </span>
            </div>
            <div
              aria-label={`Step ${stepIndex + 1} of ${steps.length}`}
              className="hidden flex-1 items-center gap-2 lg:flex"
            >
              {steps.map((item, index) => (
                <span
                  className={`h-px flex-1 ${
                    index <= stepIndex
                      ? "bg-[color:var(--color-accent)]"
                      : "bg-[color:var(--color-border)]"
                  }`}
                  key={item}
                />
              ))}
            </div>
            <span className="text-xs text-[color:var(--color-text-faint)]">
              {stepIndex + 1} / {steps.length}
            </span>
            {onClose ? (
              <IconButton
                icon="close"
                label="Close companion creation"
                onClick={onClose}
              />
            ) : null}
          </header>

          <div
            className="min-h-0 flex-1 overflow-y-auto px-5 py-8 sm:px-10 sm:py-10 xl:px-14"
            data-onboarding-scroll
          >
            <div className="mx-auto max-w-2xl reveal-up" key={step}>
              {step === "presence" ? (
                <PresenceStep
                  draft={draft}
                  firstName={firstName}
                  firstMeeting={!creatingAnother}
                  setDraft={setDraft}
                  update={update}
                />
              ) : null}
              {step === "relationship" ? (
                <RelationshipStep
                  draft={draft}
                  setDraft={setDraft}
                  update={update}
                />
              ) : null}
              {step === "opening" ? (
                <OpeningStep draft={draft} firstName={firstName} update={update} />
              ) : null}
              <div className="mt-6">
                <Feedback error={error} notice={null} />
              </div>
            </div>
          </div>

          <footer className="safe-area-composer flex items-center justify-between gap-3 border-t border-[color:var(--color-border)] bg-[color:var(--color-canvas)] px-5 py-4 sm:px-8">
            <div className="flex items-center gap-3">
              {stepIndex > 0 ? (
                <QuietButton disabled={submitting} onClick={back}>
                  <span className="flex items-center gap-2">
                    <Icon className="h-4 w-4" name="arrow-left" />
                    Back
                  </span>
                </QuietButton>
              ) : null}
              <span className="hidden text-xs text-[color:var(--color-text-faint)] sm:inline">
                Draft kept in this tab
              </span>
            </div>
            {step === "opening" ? (
              <PrimaryButton
                disabled={!canContinue || submitting}
                onClick={() => void finish()}
              >
                {submitting
                  ? "Saving…"
                  : creatingAnother
                    ? `Meet ${companionName}`
                    : "Begin the conversation"}
              </PrimaryButton>
            ) : (
              <PrimaryButton
                disabled={!canContinue || submitting}
                onClick={next}
              >
                Continue
              </PrimaryButton>
            )}
          </footer>
        </section>
      </div>
    </div>
  );
}

function PresenceStep({
  draft,
  firstName,
  firstMeeting,
  setDraft,
  update
}: StepProps & {
  firstName: string;
  firstMeeting: boolean;
  setDraft: (draft: CharacterDraft) => void;
}) {
  const selectedDisposition = startingDispositionFromDraft(draft);
  return (
    <StepIntro
      description="Choose the impression that matters now. A deterministic SFW profile fills the deeper fields, ready for you to review later."
      eyebrow={firstMeeting ? `Welcome, ${firstName}` : "Another companion"}
      title="Who are you hoping to meet?"
    >
      <div className="grid gap-5 sm:grid-cols-2">
        <InputField label="Their name">
          <input
            className={fieldClass}
            data-onboarding-first
            maxLength={120}
            onChange={(event) => update("name", event.target.value)}
            placeholder="A name that feels right"
            value={draft.name}
          />
        </InputField>
        <InputField label="Their atmosphere">
          <input
            className={fieldClass}
            maxLength={2000}
            onChange={(event) => update("description", event.target.value)}
            placeholder="Candlelight and candour; rain against glass…"
            value={draft.description}
          />
        </InputField>
      </div>

      <fieldset>
        <legend className="text-sm text-[color:var(--color-text-soft)]">
          Starting disposition
        </legend>
        <div className="mt-3 grid gap-px overflow-hidden border border-[color:var(--color-border)] sm:grid-cols-2">
          {STARTING_DISPOSITIONS.map((disposition) => (
            <button
              aria-pressed={selectedDisposition === disposition.id}
              className={`min-h-24 p-4 text-left transition ${
                selectedDisposition === disposition.id
                  ? "bg-[color:var(--color-surface-active)]"
                  : "bg-[color:var(--color-surface-quiet)] hover:bg-[color:var(--color-surface-hover)]"
              }`}
              key={disposition.id}
              onClick={() =>
                setDraft(applyStartingDisposition(draft, disposition.id))
              }
              type="button"
            >
              <span className="block font-eidolon-display text-xl text-[color:var(--color-text)]">
                {disposition.label}
              </span>
              <span className="mt-1 block text-xs leading-5 text-[color:var(--color-text-muted)]">
                {disposition.summary}
              </span>
            </button>
          ))}
        </div>
        <p className="mt-3 flex items-start gap-2 text-xs leading-5 text-[color:var(--color-text-faint)]">
          <Icon className="mt-0.5 h-4 w-4 shrink-0" name="sparkles" />
          This transparently supplies worldview, voice, humour, affection,
          conflict, and initiative defaults. It makes no provider call.
        </p>
      </fieldset>

      <fieldset>
        <legend className="text-sm text-[color:var(--color-text-soft)]">
          Companion accent
        </legend>
        <div className="mt-3 grid grid-cols-4 gap-2">
          {themes.map((theme) => (
            <button
              aria-pressed={draft.visual_theme === theme.id}
              className={`min-h-14 border px-2 text-xs transition ${
                draft.visual_theme === theme.id
                  ? "border-[color:var(--color-accent)] bg-[color:var(--color-surface-active)] text-[color:var(--color-text)]"
                  : "border-[color:var(--color-border)] text-[color:var(--color-text-muted)] hover:border-[color:var(--color-border-strong)]"
              }`}
              key={theme.id}
              onClick={() => update("visual_theme", theme.id)}
              type="button"
            >
              {theme.label}
            </button>
          ))}
        </div>
      </fieldset>
    </StepIntro>
  );
}

function RelationshipStep({
  draft,
  setDraft,
  update
}: StepProps & { setDraft: (draft: CharacterDraft) => void }) {
  return (
    <StepIntro
      description="Direction is an intention, never a promise of closeness. Your boundary is authoritative from the first turn."
      eyebrow="The space between you"
      title="How should this begin?"
    >
      <fieldset>
        <legend className="sr-only">Relationship direction</legend>
        <div className="grid gap-px overflow-hidden border border-[color:var(--color-border)] sm:grid-cols-2">
          {relationshipDirections.map((direction) => (
            <button
              aria-pressed={draft.relationship_type === direction.label}
              className={`min-h-24 p-4 text-left transition ${
                draft.relationship_type === direction.label
                  ? "bg-[color:var(--color-surface-active)]"
                  : "bg-[color:var(--color-surface-quiet)] hover:bg-[color:var(--color-surface-hover)]"
              }`}
              key={direction.label}
              onClick={() =>
                setDraft(applyRelationshipDirection(draft, direction.label))
              }
              type="button"
            >
              <span className="block font-eidolon-display text-xl">
                {direction.label}
              </span>
              <span className="mt-1 block text-xs leading-5 text-[color:var(--color-text-muted)]">
                {direction.detail}
              </span>
            </button>
          ))}
        </div>
      </fieldset>
      <InputField label="One communication boundary that matters">
        <textarea
          className={`${fieldClass} min-h-28 resize-none`}
          maxLength={4000}
          onChange={(event) => update("boundary_notes", event.target.value)}
          placeholder="Be direct when you disagree; never use guilt or pressure; ask before offering advice…"
          value={draft.boundary_notes}
        />
      </InputField>
      <p className="flex items-start gap-2 text-xs leading-5 text-[color:var(--color-text-faint)]">
        <Icon className="mt-0.5 h-4 w-4 shrink-0 text-[color:var(--color-accent)]" name="shield" />
        Structural privacy, consent, and safety boundaries remain active in
        every mode. Adult eligibility is separate and stays off until configured
        later.
      </p>
    </StepIntro>
  );
}

function OpeningStep({
  draft,
  firstName,
  update
}: StepProps & { firstName: string }) {
  return (
    <StepIntro
      description="Set an opening line. It can establish atmosphere, but it must not invent a shared past."
      eyebrow="The first moment"
      title={`Begin with ${draft.name.trim() || "your companion"}.`}
    >
      <div className="border-y border-[color:var(--color-border)] py-8 text-center sm:py-10">
        <CompanionPortrait
          name={draft.name || "Eidolon"}
          size="large"
          theme={draft.visual_theme}
        />
        <p className="mt-6 text-xs text-[color:var(--color-text-muted)]">
          Opening a conversation with {firstName}
        </p>
        <textarea
          autoFocus
          aria-label="Opening line"
          className="mx-auto mt-4 block min-h-24 w-full max-w-xl resize-none bg-transparent text-center font-eidolon-display text-2xl leading-8 text-[color:var(--color-text)] outline-none placeholder:text-[color:var(--color-text-faint)] sm:text-3xl"
          maxLength={600}
          onChange={(event) => update("greeting", event.target.value)}
          placeholder="Tell me what kind of moment this is."
          value={draft.greeting}
        />
      </div>
      <div className="flex items-start gap-3 border-l border-[color:var(--color-accent)] pl-4 text-xs leading-5 text-[color:var(--color-text-muted)]">
        <Icon className="mt-0.5 h-4 w-4 shrink-0" name="settings" />
        <p>
          After saving, Settings contains the complete authored profile:
          identity, speech, humour, affection, conflict, scenario, memory,
          privacy, proactive presence, and adult eligibility.
        </p>
      </div>
    </StepIntro>
  );
}

function StepIntro({
  eyebrow,
  title,
  description,
  children
}: {
  eyebrow: string;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <div>
      <p className="eidolon-eyebrow">{eyebrow}</p>
      <h1
        className="mt-4 font-eidolon-display text-4xl leading-[1.04] text-balance sm:text-5xl"
        id="onboarding-title"
      >
        {title}
      </h1>
      <p className="mt-5 max-w-xl text-sm leading-6 text-[color:var(--color-text-muted)]">
        {description}
      </p>
      <div className="mt-8 space-y-6">{children}</div>
    </div>
  );
}

function InputField({
  label,
  children
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="block text-sm text-[color:var(--color-text-soft)]">
      {label}
      <span className="mt-2 block">{children}</span>
    </label>
  );
}

type StepProps = {
  draft: CharacterDraft;
  update: <K extends keyof CharacterDraft>(
    field: K,
    value: CharacterDraft[K]
  ) => void;
};

function stepReady(step: OnboardingStep, draft: CharacterDraft): boolean {
  if (step === "presence") {
    return Boolean(draft.name.trim() && draft.description.trim());
  }
  if (step === "relationship") {
    return Boolean(
      draft.relationship_type.trim() && draft.boundary_notes.trim()
    );
  }
  return Boolean(draft.greeting.trim());
}

function stepError(step: OnboardingStep): string {
  if (step === "presence") {
    return "Give them a name and an atmosphere before continuing.";
  }
  if (step === "relationship") {
    return "Choose a relationship direction and add one communication boundary.";
  }
  return "Write the opening line for your first conversation.";
}

function isDraftSnapshot(
  value: unknown
): value is { draft: Record<string, unknown>; step: string } {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return false;
  }
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.draft === "object" &&
    candidate.draft !== null &&
    !Array.isArray(candidate.draft) &&
    typeof candidate.step === "string"
  );
}

function restoredOnboardingStep(value: string): OnboardingStep {
  if (steps.includes(value as OnboardingStep)) {
    return value as OnboardingStep;
  }
  if (value === "relationship") return "relationship";
  if (value === "begin") return "opening";
  return "presence";
}

function restoreCharacterDraft(
  initial: CharacterDraft,
  stored: Record<string, unknown>
): CharacterDraft {
  const restored = { ...initial };
  for (const key of Object.keys(initial) as Array<keyof CharacterDraft>) {
    const value = stored[key];
    if (typeof value === typeof initial[key]) {
      (restored[key] as CharacterDraft[typeof key]) =
        value as CharacterDraft[typeof key];
    }
  }
  return restored;
}
