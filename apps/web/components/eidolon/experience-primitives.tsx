import type { ButtonHTMLAttributes, ReactNode } from "react";

import { Icon, type IconName } from "./icons";

export function EidolonWordmark({ compact = false }: { compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-3" aria-label="Eidolon">
      <svg
        aria-hidden="true"
        className={`${compact ? "h-8 w-8" : "h-9 w-9"} text-[color:var(--color-text)]`}
        viewBox="0 0 64 64"
      >
        <path
          d="M32 4 54 18 49 48 32 60 15 48 10 18 32 4Z"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
        />
        <path
          d="M32 12c9.6 5.3 14.4 12 14.4 20S41.6 46.7 32 52C22.4 46.7 17.6 40 17.6 32S22.4 17.3 32 12Z"
          fill="none"
          stroke="var(--color-accent)"
          strokeWidth="1.5"
        />
        <path d="M32 17v30M23 32h18" stroke="currentColor" strokeLinecap="round" strokeWidth="1.5" />
        <circle cx="32" cy="32" fill="var(--color-accent)" r="2.4" />
      </svg>
      <span className={`font-eidolon-display leading-none ${compact ? "text-xl" : "text-2xl"}`}>
        Eidolon
      </span>
    </span>
  );
}

export function CompanionSigil({
  name,
  theme,
  size = "medium",
  quiet = false,
  decorative = false
}: {
  name: string;
  theme?: string;
  size?: "small" | "medium" | "large";
  quiet?: boolean;
  decorative?: boolean;
}) {
  const resolvedTheme = normalizedTheme(theme) || themeFromName(name);
  const geometry = sigilGeometry(`${name.trim().toLocaleLowerCase()}:${resolvedTheme}`);
  const sizes = {
    small: "h-10 w-10",
    medium: "h-14 w-14",
    large: "h-28 w-28 sm:h-32 sm:w-32"
  };
  return (
    <span
      aria-hidden={decorative ? "true" : undefined}
      aria-label={decorative ? undefined : `${name} companion sigil`}
      className={`${sizes[size]} eidolon-sigil inline-grid shrink-0 place-items-center text-[color:var(--color-accent-soft)] ${quiet ? "opacity-70" : ""}`}
      data-sigil-theme={resolvedTheme}
      role={decorative ? undefined : "img"}
    >
      <svg
        aria-hidden="true"
        className="h-full w-full overflow-visible"
        viewBox="0 0 64 64"
      >
        <path
          d="M32 3 55 17 51 47 32 61 13 47 9 17 32 3Z"
          fill="var(--color-surface)"
          stroke="var(--color-border-strong)"
          strokeWidth="1.2"
        />
        <g transform={`rotate(${geometry.rotation} 32 32)`}>
          <path
            d={geometry.orbit}
            fill="none"
            stroke="currentColor"
            strokeLinecap="round"
            strokeWidth="1.7"
          />
          <path
            d={geometry.chord}
            fill="none"
            stroke="var(--color-text-muted)"
            strokeLinecap="round"
            strokeWidth="1.25"
          />
          <circle cx={geometry.nodeX} cy={geometry.nodeY} fill="currentColor" r="2.2" />
        </g>
        <path
          d="M32 15v34"
          stroke="var(--color-border-strong)"
          strokeLinecap="round"
          strokeWidth="1"
        />
        <circle cx="32" cy="32" fill="var(--color-surface)" r="3.4" stroke="currentColor" strokeWidth="1.4" />
      </svg>
    </span>
  );
}

// Keep the retained import name while every consumer moves from portraits to code-native sigils.
export const CompanionPortrait = CompanionSigil;

const themes = ["ember", "cedar", "rain", "plum"] as const;

function themeFromName(name: string): string {
  const hash = stableHash(name);
  return themes[hash % themes.length];
}

function normalizedTheme(theme: string | undefined): string | null {
  return theme && themes.includes(theme as (typeof themes)[number]) ? theme : null;
}

function stableHash(value: string): number {
  let hash = 2166136261;
  for (const character of value) {
    hash ^= character.codePointAt(0) ?? 0;
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function sigilGeometry(seed: string) {
  const hash = stableHash(seed);
  const left = 17 + (hash % 7);
  const right = 47 - ((hash >>> 4) % 7);
  const crest = 13 + ((hash >>> 8) % 8);
  const base = 51 - ((hash >>> 12) % 7);
  const nodeX = 22 + ((hash >>> 16) % 21);
  const nodeY = 20 + ((hash >>> 21) % 25);
  return {
    rotation: ((hash >>> 26) % 6) * 15 - 37.5,
    orbit: `M32 ${crest} C${right} ${crest + 5},${right} ${base - 4},32 ${base} C${left} ${base - 4},${left} ${crest + 5},32 ${crest}Z`,
    chord: `M${left + 2} ${nodeY} Q32 ${crest + 9} ${right - 2} ${64 - nodeY}`,
    nodeX,
    nodeY
  };
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return (
    <p className="eidolon-eyebrow">
      {children}
    </p>
  );
}

export function PageHeading({
  eyebrow,
  title,
  description,
  action
}: {
  eyebrow: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-5 border-b border-[color:var(--color-border)] pb-8 sm:flex-row sm:items-end sm:justify-between">
      <div className="max-w-2xl">
        <Eyebrow>{eyebrow}</Eyebrow>
        <h1 className="mt-3 font-eidolon-display text-4xl leading-none text-[color:var(--color-text-strong)] sm:text-5xl">
          {title}
        </h1>
        <p className="mt-4 max-w-xl text-sm leading-6 text-[color:var(--color-text-muted)] sm:text-[0.95rem]">
          {description}
        </p>
      </div>
      {action}
    </header>
  );
}

export function IconButton({
  icon,
  label,
  className = "",
  ...props
}: {
  icon: IconName;
  label: string;
  className?: string;
} & Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children">) {
  return (
    <button
      aria-label={label}
      className={`grid h-11 w-11 shrink-0 place-items-center rounded-[var(--radius-md)] border border-[color:var(--color-border)] bg-[color:var(--color-surface-quiet)] text-[color:var(--color-text-muted)] transition hover:border-[color:var(--color-border-strong)] hover:bg-[color:var(--color-surface-hover)] hover:text-[color:var(--color-text)] disabled:cursor-not-allowed disabled:opacity-35 ${className}`}
      title={label}
      type="button"
      {...props}
    >
      <Icon name={icon} />
    </button>
  );
}

export function PrimaryButton({
  children,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={`min-h-11 rounded-[var(--radius-md)] border border-[color:var(--color-text)] bg-[color:var(--color-text)] px-5 text-sm font-semibold text-[color:var(--color-accent-ink)] transition hover:bg-[color:var(--color-text-strong)] disabled:cursor-not-allowed disabled:opacity-45 ${className}`}
      type="button"
      {...props}
    >
      {children}
    </button>
  );
}

export function QuietButton({
  children,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={`min-h-11 rounded-[var(--radius-md)] border border-[color:var(--color-border)] bg-transparent px-4 text-sm text-[color:var(--color-text-soft)] transition hover:border-[color:var(--color-border-strong)] hover:bg-[color:var(--color-surface-hover)] hover:text-[color:var(--color-text)] disabled:cursor-not-allowed disabled:opacity-40 ${className}`}
      type="button"
      {...props}
    >
      {children}
    </button>
  );
}

export function Field({
  label,
  hint,
  children
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="text-sm font-medium text-[color:var(--color-text-soft)]">{label}</span>
      {hint ? <span className="ml-2 text-xs text-[color:var(--color-text-faint)]">{hint}</span> : null}
      <span className="mt-2 block">{children}</span>
    </label>
  );
}

export const fieldClass =
  "eidolon-field min-h-11 px-4 py-3 text-sm leading-6 outline-none placeholder:text-[color:var(--color-text-faint)]";

export function Toggle({
  checked,
  disabled = false,
  label,
  detail,
  onChange
}: {
  checked: boolean;
  disabled?: boolean;
  label: string;
  detail?: string;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className={`flex items-center justify-between gap-5 py-3 ${disabled ? "opacity-45" : ""}`}>
      <span>
        <span className="block text-sm text-[color:var(--color-text)]">{label}</span>
        {detail ? <span className="mt-1 block text-xs leading-5 text-[color:var(--color-text-faint)]">{detail}</span> : null}
      </span>
      <span className="relative shrink-0">
        <input
          checked={checked}
          className="peer sr-only"
          disabled={disabled}
          onChange={(event) => onChange(event.target.checked)}
          type="checkbox"
        />
        <span className="block h-6 w-11 rounded-full border border-[color:var(--color-border)] bg-[color:var(--color-surface-hover)] transition peer-checked:border-[color:var(--color-accent)] peer-checked:bg-[color:var(--color-accent-deep)] peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[color:var(--color-accent-soft)]" />
        <span className="absolute left-1 top-1 h-4 w-4 rounded-full bg-[color:var(--color-text-muted)] transition peer-checked:translate-x-5 peer-checked:bg-[color:var(--color-text-strong)]" />
      </span>
    </label>
  );
}

export function Feedback({ error, notice }: { error: string | null; notice: string | null }) {
  if (!error && !notice) {
    return null;
  }
  return (
    <div
      aria-live="polite"
      className={`rounded-[var(--radius-md)] border px-4 py-3 text-sm leading-5 ${
        error
          ? "border-[color:var(--color-danger)]/30 bg-[color:var(--color-danger-deep)]/15 text-[color:var(--color-danger-soft)]"
          : "border-[color:var(--color-accent)]/25 bg-[color:var(--color-accent-deep)]/10 text-[color:var(--color-accent-soft)]"
      }`}
      role={error ? "alert" : "status"}
    >
      {error ?? notice}
    </div>
  );
}

export function EmptyExperience({
  icon,
  title,
  children,
  action
}: {
  icon: IconName;
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center px-6 py-16 text-center">
      <div className="grid h-12 w-12 place-items-center border-y border-[color:var(--color-accent)]/30 text-[color:var(--color-accent)]">
        <Icon name={icon} />
      </div>
      <h2 className="mt-5 font-eidolon-display text-2xl text-[color:var(--color-text)]">{title}</h2>
      <div className="mt-3 text-sm leading-6 text-[color:var(--color-text-muted)]">{children}</div>
      {action ? <div className="mt-6">{action}</div> : null}
    </div>
  );
}
