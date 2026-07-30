"use client";

import { type FormEvent, useState } from "react";

import type { AuthMode } from "./types";
import { EidolonWordmark, Feedback, fieldClass } from "./experience-primitives";
import { Icon } from "./icons";

type AuthStage = "submitting" | "opening" | null;

export function AuthScreen({
  authMode,
  onModeChange,
  email,
  setEmail,
  password,
  setPassword,
  displayName,
  setDisplayName,
  busy,
  authStage,
  error,
  notice,
  onSubmit
}: {
  authMode: AuthMode;
  onModeChange: (mode: AuthMode) => void;
  email: string;
  setEmail: (value: string) => void;
  password: string;
  setPassword: (value: string) => void;
  displayName: string;
  setDisplayName: (value: string) => void;
  busy: boolean;
  authStage: AuthStage;
  error: string | null;
  notice: string | null;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  const [passwordVisible, setPasswordVisible] = useState(false);
  const registering = authMode === "register";
  const actionLabel =
    authStage === "opening"
      ? "Opening your room"
      : authStage === "submitting"
        ? registering
          ? "Creating your space"
          : "Returning to your space"
        : registering
          ? "Begin your story"
          : "Enter your room";

  return (
    <main className="eidolon-room relative min-h-[100svh] overflow-hidden text-[color:var(--color-text)]">
      <div className="safe-area-auth-top safe-area-auth-bottom relative z-10 mx-auto flex min-h-[100svh] w-full max-w-5xl flex-col px-5 sm:px-10 lg:px-12">
        <header className="flex items-center justify-between border-b border-[color:var(--color-border)] pb-5">
          <EidolonWordmark />
          <span className="hidden text-xs text-[color:var(--color-text-faint)] sm:block">
            Private · text-only · under your control
          </span>
        </header>

        <section className="my-auto grid gap-12 py-12 lg:grid-cols-[minmax(0,1.15fr)_minmax(20rem,0.85fr)] lg:items-center lg:gap-20">
          <div className="reveal-up">
            <p className="eidolon-eyebrow">Eidolon Nocturne</p>
            <h1 className="mt-6 max-w-2xl font-eidolon-display text-5xl leading-[0.98] text-balance sm:text-6xl lg:text-7xl">
              A private room for conversations that keep their shape.
            </h1>
            <p className="mt-7 max-w-xl text-base leading-7 text-[color:var(--color-text-muted)]">
              Write without an audience. Choose what becomes continuity, revise what is
              remembered, and remove what no longer belongs.
            </p>
            <dl className="mt-10 grid max-w-xl gap-5 border-y border-[color:var(--color-border)] py-6 sm:grid-cols-3">
              <AuthPromise icon="lock" label="Private" detail="Account-bound conversations" />
              <AuthPromise icon="bookmark" label="Continuous" detail="Memory you can inspect" />
              <AuthPromise icon="shield" label="Yours" detail="Boundaries and deletion controls" />
            </dl>
          </div>

          <div className="reveal-up-delayed border-t border-[color:var(--color-border-strong)] pt-7 lg:border-l lg:border-t-0 lg:pl-12 lg:pt-0">
            <div>
              <p className="eidolon-eyebrow">
                {registering ? "Create your private account" : "Return to Eidolon"}
              </p>
              <h2 className="mt-4 font-eidolon-display text-4xl leading-tight">
                {registering ? "Begin quietly." : "Open your room."}
              </h2>
              <p className="mt-3 text-sm leading-6 text-[color:var(--color-text-muted)]">
                {registering
                  ? "The next meeting asks only for the essentials. Every deeper choice remains editable."
                  : "Your conversations and continuity remain attached to your account."}
              </p>
            </div>

            <div className="mt-8 grid grid-cols-2 border-b border-[color:var(--color-border)]" role="group" aria-label="Account action">
              <button
                aria-pressed={!registering}
                className={`min-h-11 border-b px-2 text-sm transition ${!registering ? "border-[color:var(--color-accent)] text-[color:var(--color-text)]" : "border-transparent text-[color:var(--color-text-muted)] hover:text-[color:var(--color-text)]"}`}
                disabled={busy}
                onClick={() => onModeChange("login")}
                type="button"
              >
                Sign in
              </button>
              <button
                aria-pressed={registering}
                className={`min-h-11 border-b px-2 text-sm transition ${registering ? "border-[color:var(--color-accent)] text-[color:var(--color-text)]" : "border-transparent text-[color:var(--color-text-muted)] hover:text-[color:var(--color-text)]"}`}
                disabled={busy}
                onClick={() => onModeChange("register")}
                type="button"
              >
                Register
              </button>
            </div>

            <form className="mt-7 space-y-5" onSubmit={onSubmit}>
              {registering ? (
                <label className="block">
                  <span className="text-sm text-[color:var(--color-text-soft)]">What should your companion call you?</span>
                  <input
                    autoComplete="name"
                    className={`${fieldClass} mt-2`}
                    disabled={busy}
                    maxLength={120}
                    onChange={(event) => setDisplayName(event.target.value)}
                    placeholder="Your name"
                    value={displayName}
                  />
                </label>
              ) : null}
              <label className="block">
                <span className="text-sm text-[color:var(--color-text-soft)]">Email</span>
                <input
                  autoCapitalize="none"
                  autoComplete="email"
                  className={`${fieldClass} mt-2`}
                  disabled={busy}
                  inputMode="email"
                  maxLength={320}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@example.com"
                  required
                  type="email"
                  value={email}
                />
              </label>
              <label className="block">
                <span className="text-sm text-[color:var(--color-text-soft)]">Password</span>
                <span className="relative mt-2 block">
                  <input
                    autoComplete={registering ? "new-password" : "current-password"}
                    className={`${fieldClass} pr-16`}
                    disabled={busy}
                    maxLength={256}
                    minLength={registering ? 12 : 1}
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder={registering ? "At least 12 characters" : "Your password"}
                    required
                    type={passwordVisible ? "text" : "password"}
                    value={password}
                  />
                  <button aria-pressed={passwordVisible} className="absolute inset-y-0 right-1 min-w-14 rounded-[var(--radius-sm)] text-xs text-[color:var(--color-text-muted)] transition hover:text-[color:var(--color-text)]" disabled={busy} onClick={() => setPasswordVisible((visible) => !visible)} type="button">{passwordVisible ? "Hide" : "Show"}</button>
                </span>
              </label>

              <Feedback error={error} notice={notice} />

              <button
                className="flex min-h-12 w-full items-center justify-center gap-2 rounded-[var(--radius-md)] border border-[color:var(--color-text)] bg-[color:var(--color-text)] px-5 text-sm font-semibold text-[color:var(--color-accent-ink)] transition hover:bg-[color:var(--color-text-strong)] disabled:cursor-wait disabled:opacity-55"
                disabled={busy}
                type="submit"
              >
                {actionLabel}
                {!busy ? <Icon className="h-4 w-4 rotate-90" name="arrow-up" /> : null}
              </button>
            </form>

            <p className="mt-6 text-center text-xs leading-5 text-[color:var(--color-text-faint)]">
              Password managers and browser autofill are supported. Registration may be
              limited by the operator of this private deployment.
            </p>
          </div>
        </section>

        <footer className="flex flex-col gap-2 border-t border-[color:var(--color-border)] pt-5 text-xs text-[color:var(--color-text-faint)] sm:flex-row sm:items-center sm:justify-between">
          <span>No public profile, social feed, voice, or avatar.</span>
          <span aria-label="Reserved for legal and privacy information">Privacy &amp; legal information</span>
        </footer>
      </div>
    </main>
  );
}

function AuthPromise({ icon, label, detail }: { icon: "bookmark" | "lock" | "shield"; label: string; detail: string }) {
  return (
    <div>
      <dt className="flex items-center gap-2 text-sm text-[color:var(--color-text-soft)]">
        <Icon className="h-4 w-4 text-[color:var(--color-accent)]" name={icon} />
        {label}
      </dt>
      <dd className="mt-1 text-xs leading-5 text-[color:var(--color-text-faint)]">{detail}</dd>
    </div>
  );
}
