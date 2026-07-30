"use client";

import { useCallback, useEffect, useState } from "react";

import { apiJson } from "@/lib/api";

import { Icon } from "./icons";
import type { ProactiveInboxItem } from "./types";

export function ProactiveInbox({
  token,
  characterId,
  characterName,
  onReturnToChat,
  onUnreadChange
}: {
  token: string;
  characterId: string | null;
  characterName: string;
  onReturnToChat: (item: ProactiveInboxItem) => void;
  onUnreadChange: (count: number) => void;
}) {
  const [items, setItems] = useState<ProactiveInboxItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionId, setActionId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!characterId) {
      setItems([]);
      setLoading(false);
      onUnreadChange(0);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const next = await fetchProactiveInbox(token, characterId);
      setItems(next);
      onUnreadChange(next.filter((item) => item.state === "delivered").length);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The inbox could not be opened.");
    } finally {
      setLoading(false);
    }
  }, [characterId, onUnreadChange, token]);

  useEffect(() => {
    if (!characterId) return;
    let active = true;
    void fetchProactiveInbox(token, characterId)
      .then((next) => {
        if (!active) return;
        setItems(next);
        setLoading(false);
        onUnreadChange(next.filter((item) => item.state === "delivered").length);
      })
      .catch((caught) => {
        if (!active) return;
        setError(caught instanceof Error ? caught.message : "The inbox could not be opened.");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [characterId, onUnreadChange, token]);

  async function open(item: ProactiveInboxItem) {
    setActionId(item.id);
    setError(null);
    try {
      const value = await apiJson<unknown>(`/proactive/${item.id}/open`, {
        method: "POST",
        token
      });
      const updated = proactiveInboxItem(value);
      if (!updated) throw new Error("The companion note returned an unreadable response.");
      replace(updated);
      onReturnToChat(updated);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "That note could not be opened.");
    } finally {
      setActionId(null);
    }
  }

  async function dismiss(
    item: ProactiveInboxItem,
    feedback: "irrelevant" | "mute_similar" | null
  ) {
    setActionId(item.id);
    setError(null);
    try {
      await apiJson(`/proactive/${item.id}/dismiss`, {
        body: JSON.stringify({ feedback }),
        method: "POST",
        token
      });
      const next = items.filter((candidate) => candidate.id !== item.id);
      setItems(next);
      onUnreadChange(next.filter((candidate) => candidate.state === "delivered").length);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "That note could not be dismissed.");
    } finally {
      setActionId(null);
    }
  }

  function replace(updated: ProactiveInboxItem) {
    const next = items.map((item) => (item.id === updated.id ? updated : item));
    setItems(next);
    onUnreadChange(next.filter((item) => item.state === "delivered").length);
  }

  return (
    <section className="mx-auto w-full max-w-4xl px-5 py-8 sm:px-8 sm:py-12">
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="eidolon-eyebrow">Private correspondence</p>
          <h1 className="mt-2 font-eidolon-display text-4xl text-[var(--color-text)]">Letters</h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-[var(--color-text-muted)]">
            Restrained notes from {characterName} and reminders you requested. Conversation
            details never appear in an external notification preview.
          </p>
        </div>
        <button className="rounded-[var(--radius-sm)] border border-[color:var(--color-border)] px-3 py-2 text-xs text-[var(--color-text-muted)] transition hover:border-[color:var(--color-border-strong)] hover:text-[var(--color-text-soft)]" onClick={() => void load()} type="button">
          Refresh
        </button>
      </div>

      {error ? <p className="mt-6 rounded-[var(--radius-md)] border border-[var(--color-accent)]/30 bg-[var(--color-accent)]/10 p-4 text-sm text-[var(--color-danger-soft)]">{error}</p> : null}
      {loading ? <p className="mt-12 text-sm text-[var(--color-text-faint)]">Opening the inbox…</p> : null}
      {!loading && items.length === 0 ? (
        <div className="mt-10 border-y border-[color:var(--color-border)] bg-[color:var(--color-surface-quiet)] p-8 text-center">
          <Icon className="mx-auto h-6 w-6 text-[var(--color-accent)]" name="moon" />
          <h2 className="mt-4 font-eidolon-display text-xl text-[var(--color-text-soft)]">Nothing waiting</h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[var(--color-text-muted)]">
            Notes stay restrained: they need real context, a suitable time, and room under your
            frequency limits.
          </p>
        </div>
      ) : null}

      <div className="mt-8 space-y-4">
        {items.map((item) => {
          const unread = item.state === "delivered";
          const busy = actionId === item.id;
          return (
            <article className={`border-y p-5 sm:p-6 ${unread ? "border-[var(--color-accent)]/30 bg-[var(--color-surface-active)]" : "border-[color:var(--color-border)] bg-[color:var(--color-surface-quiet)]"}`} key={item.id}>
              <div className="flex items-start gap-4">
                <span aria-hidden="true" className={`mt-1 h-2 w-2 shrink-0 rounded-full ${unread ? "bg-[var(--color-accent)]" : "bg-[color:var(--color-surface-hover)]"}`} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <p className="text-[0.65rem] uppercase tracking-[0.15em] text-[var(--color-accent)]">
                      {unread ? <span className="sr-only">Unread. </span> : null}
                      {item.initiative_kind === "reminder" ? "Your reminder" : "Companion note"} · {humanCategory(item.candidate_type)}
                    </p>
                    {item.delivered_at ? <time className="text-[0.65rem] text-[var(--color-text-faint)]" dateTime={item.delivered_at}>{new Date(item.delivered_at).toLocaleString()}</time> : null}
                  </div>
                  <p className="mt-3 font-eidolon-display text-lg leading-7 text-[var(--color-text-soft)]">
                    {item.message_preview}
                  </p>
                  <p className="mt-3 text-xs leading-5 text-[var(--color-text-muted)]">{item.rationale}</p>
                  <div className="mt-5 flex flex-wrap gap-2">
                    <button className="rounded-[var(--radius-sm)] bg-[var(--color-accent)] px-3.5 py-2 text-xs font-medium text-[var(--color-surface)] transition hover:bg-[var(--color-accent)] disabled:opacity-50" disabled={busy} onClick={() => void open(item)} type="button">Return to chat</button>
                    <button className="rounded-[var(--radius-sm)] border border-[color:var(--color-border)] px-3.5 py-2 text-xs text-[var(--color-text-muted)] transition hover:border-[color:var(--color-border-strong)] hover:text-[var(--color-text-soft)] disabled:opacity-50" disabled={busy} onClick={() => void dismiss(item, null)} type="button">Dismiss</button>
                    <button className="rounded-[var(--radius-sm)] border border-[color:var(--color-border)] px-3.5 py-2 text-xs text-[var(--color-text-muted)] transition hover:border-[color:var(--color-border-strong)] hover:text-[var(--color-text-soft)] disabled:opacity-50" disabled={busy} onClick={() => void dismiss(item, "irrelevant")} type="button">Not relevant</button>
                    <button className="rounded-[var(--radius-sm)] border border-[color:var(--color-border)] px-3.5 py-2 text-xs text-[var(--color-text-muted)] transition hover:border-[color:var(--color-border-strong)] hover:text-[var(--color-text-soft)] disabled:opacity-50" disabled={busy} onClick={() => void dismiss(item, "mute_similar")} type="button">Mute similar</button>
                  </div>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}

function proactiveInboxItems(value: unknown): ProactiveInboxItem[] {
  return Array.isArray(value)
    ? value.map(proactiveInboxItem).filter((item): item is ProactiveInboxItem => item !== null)
    : [];
}

export async function fetchProactiveInbox(
  token: string,
  characterId: string
): Promise<ProactiveInboxItem[]> {
  const value = await apiJson<unknown>(
    `/proactive?view=inbox&character_id=${encodeURIComponent(characterId)}`,
    { token }
  );
  return proactiveInboxItems(value);
}

function proactiveInboxItem(value: unknown): ProactiveInboxItem | null {
  if (!value || typeof value !== "object") return null;
  const item = value as Record<string, unknown>;
  if (
    typeof item.id !== "string" ||
    typeof item.character_id !== "string" ||
    typeof item.candidate_type !== "string" ||
    typeof item.initiative_kind !== "string" ||
    typeof item.rationale !== "string" ||
    typeof item.state !== "string" ||
    typeof item.notification_preview !== "string" ||
    typeof item.created_at !== "string" ||
    typeof item.updated_at !== "string"
  ) return null;
  return item as ProactiveInboxItem;
}

function humanCategory(value: string): string {
  const labels: Record<string, string> = {
    callback: "callback",
    check_in: "check-in",
    follow_up: "follow-up",
    milestone: "milestone",
    queued_thought: "queued thought",
    reminder: "reminder",
    routine: "routine",
    suggestion: "suggestion"
  };
  return labels[value] ?? value.replaceAll("_", " ");
}
