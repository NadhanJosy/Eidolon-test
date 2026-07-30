"use client";

import { Fragment, type FormEvent, type KeyboardEvent } from "react";
import { useEffect, useMemo, useRef, useState } from "react";

import { characterOpeningGreeting } from "./controller-utils";
import { CompanionPortrait, Feedback, IconButton, PrimaryButton, QuietButton, fieldClass } from "./experience-primitives";
import { Icon } from "./icons";
import { LivingThreadsPopover } from "./living-threads";
import { MessageContent } from "./message-content";
import type {
  Character,
  ContinuityReceipt,
  ContinuityThread,
  ContentMode,
  ConversationPrivacyMode,
  ConversationScenarioMode,
  Message,
  StreamFailure,
  StreamPhase
} from "./types";

type MemoryCapturePolicy = {
  standardEnabled: boolean;
  adultEnabled: boolean;
};

export function ChatSurface({
  character,
  conversationId,
  editableTitle,
  setEditableTitle,
  privacyMode,
  contentMode,
  scenarioMode,
  scenarioText,
  scenarioDraft,
  characterScenario,
  setScenarioDraft,
  memoryCapturePolicy,
  rememberedMessageIds,
  rememberingMessageId,
  messages,
  loading,
  unreadAfter,
  pendingOutgoingContent,
  streamingContent,
  streamPhase,
  failedTurn,
  draft,
  setDraft,
  privateTurn,
  setPrivateTurn,
  sending,
  busy,
  editingMessageId,
  error,
  notice,
  onSubmit,
  onRetryFailed,
  onStop,
  onSaveTitle,
  onSetPrivacyMode,
  onSaveScenario,
  onResetScenario,
  onCancelEdit,
  onEdit,
  onReroll,
  onRemember,
  onDelete,
  onOpenMemories,
  continuityThreads,
  threadDraft,
  threadActionId,
  setThreadDraft,
  onAddContinuityThread,
  onResolveContinuityThread,
  onReopenContinuityThread,
  onDeleteContinuityThread,
  onUnreadSeen
}: {
  character: Character | null;
  conversationId: string | null;
  editableTitle: string;
  setEditableTitle: (value: string) => void;
  privacyMode: ConversationPrivacyMode;
  contentMode: ContentMode;
  scenarioMode: ConversationScenarioMode;
  scenarioText: string;
  scenarioDraft: string;
  characterScenario: string;
  setScenarioDraft: (value: string) => void;
  memoryCapturePolicy: MemoryCapturePolicy;
  rememberedMessageIds: string[];
  rememberingMessageId: string | null;
  messages: Message[];
  loading: boolean;
  unreadAfter: string | null;
  pendingOutgoingContent: string | null;
  streamingContent: string;
  streamPhase: StreamPhase | null;
  failedTurn: StreamFailure | null;
  draft: string;
  setDraft: (value: string) => void;
  privateTurn: boolean;
  setPrivateTurn: (value: boolean) => void;
  sending: boolean;
  busy: boolean;
  editingMessageId: string | null;
  error: string | null;
  notice: string | null;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onRetryFailed: () => void;
  onStop: () => void;
  onSaveTitle: () => void;
  onSetPrivacyMode: (privacyMode: ConversationPrivacyMode) => void;
  onSaveScenario: () => void;
  onResetScenario: () => void;
  onCancelEdit: () => void;
  onEdit: (message: Message) => void;
  onReroll: (message: Message) => void;
  onRemember: (message: Message) => void;
  onDelete: (message: Message) => void;
  onOpenMemories: () => void;
  continuityThreads: ContinuityThread[];
  threadDraft: string;
  threadActionId: string | null;
  setThreadDraft: (value: string) => void;
  onAddContinuityThread: (event: FormEvent<HTMLFormElement>) => void;
  onResolveContinuityThread: (thread: ContinuityThread) => void;
  onReopenContinuityThread: (thread: ContinuityThread) => void;
  onDeleteContinuityThread: (thread: ContinuityThread) => void;
  onUnreadSeen: () => void;
}) {
  const [toolsOpen, setToolsOpen] = useState(false);
  const [contextOpen, setContextOpen] = useState(false);
  const [threadsOpen, setThreadsOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const pinnedToLatestRef = useRef(true);
  const restoredConversationRef = useRef<string | null>(null);
  const lastScrollPositionRef = useRef(0);
  const unreadSeenRef = useRef(false);
  const previousStreamPhaseRef = useRef<StreamPhase | null>(null);
  const [latestBelow, setLatestBelow] = useState(false);
  const [browserOnline, setBrowserOnline] = useState(true);
  const [streamAnnouncement, setStreamAnnouncement] = useState("");
  const rememberedIds = useMemo(() => new Set(rememberedMessageIds), [rememberedMessageIds]);
  const visibleMessages = useMemo(
    () => messages.filter((message) => message.role !== "system" || message.content.trim()),
    [messages]
  );
  const latestUserMessageId = useMemo(
    () => [...messages].reverse().find((message) => message.role === "user")?.id ?? null,
    [messages]
  );
  const name = character?.name ?? "Eidolon";
  const greeting = characterOpeningGreeting(character);
  const openThreadCount = continuityThreads.filter((thread) => thread.status === "open").length;
  const unreadMessageId = useMemo(() => {
    if (!unreadAfter) return null;
    const boundary = Date.parse(unreadAfter);
    if (!Number.isFinite(boundary)) return null;
    return visibleMessages.find(
      (message) =>
        message.role === "assistant" && Date.parse(message.created_at) > boundary
    )?.id ?? null;
  }, [unreadAfter, visibleMessages]);
  const unreadMessageIdRef = useRef<string | null>(unreadMessageId);

  useEffect(() => {
    unreadMessageIdRef.current = unreadMessageId;
  }, [unreadMessageId]);

  useEffect(() => {
    if (!conversationId || loading) return;
    unreadSeenRef.current = false;
    restoredConversationRef.current = null;
    let activeScroller = scrollRef.current;
    const frame = window.requestAnimationFrame(() => {
      const scroller = scrollRef.current;
      if (!scroller) return;
      activeScroller = scroller;
      const unreadDivider = unreadMessageIdRef.current
        ? scroller.querySelector<HTMLElement>("[data-unread-divider]")
        : null;
      const stored = readScrollPosition(conversationId);
      if (unreadDivider) {
        scroller.scrollTop = Math.max(0, unreadDivider.offsetTop - 24);
      } else if (stored !== null) {
        scroller.scrollTop = Math.min(stored, scroller.scrollHeight - scroller.clientHeight);
      } else {
        scroller.scrollTop = scroller.scrollHeight;
      }
      lastScrollPositionRef.current = scroller.scrollTop;
      pinnedToLatestRef.current = isNearLatest(scroller);
      setLatestBelow(!pinnedToLatestRef.current);
      restoredConversationRef.current = conversationId;
    });
    return () => {
      window.cancelAnimationFrame(frame);
      if (
        activeScroller &&
        restoredConversationRef.current === conversationId
      ) {
        saveScrollPosition(conversationId, lastScrollPositionRef.current);
      }
    };
  }, [conversationId, loading]);

  useEffect(() => {
    if (loading || !conversationId || restoredConversationRef.current !== conversationId) return;
    const scroller = scrollRef.current;
    if (!scroller) return;
    if (pinnedToLatestRef.current) {
      scroller.scrollTop = scroller.scrollHeight;
      window.requestAnimationFrame(() => setLatestBelow(false));
    } else if (messages.length > 0 || streamPhase) {
      window.requestAnimationFrame(() => setLatestBelow(true));
    }
  }, [conversationId, loading, messages.length, pendingOutgoingContent, streamPhase, streamingContent]);

  useEffect(() => {
    const textarea = composerRef.current;
    if (!textarea) {
      return;
    }
    textarea.style.height = "0px";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 168)}px`;
  }, [draft]);

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => setBrowserOnline(navigator.onLine));
    const handleOnline = () => setBrowserOnline(true);
    const handleOffline = () => setBrowserOnline(false);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, []);

  useEffect(() => {
    function closePopover(event: globalThis.KeyboardEvent) {
      if (event.key !== "Escape") return;
      setToolsOpen(false);
      setContextOpen(false);
      setThreadsOpen(false);
    }
    document.addEventListener("keydown", closePopover);
    return () => document.removeEventListener("keydown", closePopover);
  }, []);

  useEffect(() => {
    const previousPhase = previousStreamPhaseRef.current;
    if (streamPhase && !previousPhase) {
      setStreamAnnouncement(`${name} is responding.`);
    } else if (!streamPhase && previousPhase) {
      setStreamAnnouncement(
        failedTurn ? `${name}’s response was interrupted.` : `${name}’s response is ready.`
      );
    }
    previousStreamPhaseRef.current = streamPhase;
  }, [failedTurn, name, streamPhase]);

  function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (
      event.key !== "Enter" ||
      event.shiftKey ||
      event.nativeEvent.isComposing ||
      window.matchMedia("(pointer: coarse)").matches
    ) {
      return;
    }
    event.preventDefault();
    if (browserOnline && !sending && !busy && draft.trim()) {
      event.currentTarget.form?.requestSubmit();
    }
  }

  function choosePrompt(prompt: string) {
    setDraft(prompt);
    window.requestAnimationFrame(() => composerRef.current?.focus());
  }

  function handleScroll() {
    const scroller = scrollRef.current;
    if (!scroller) return;
    const nearLatest = isNearLatest(scroller);
    lastScrollPositionRef.current = scroller.scrollTop;
    pinnedToLatestRef.current = nearLatest;
    setLatestBelow(!nearLatest);
    if (
      conversationId &&
      restoredConversationRef.current === conversationId
    ) {
      saveScrollPosition(conversationId, scroller.scrollTop);
    }
    if (nearLatest && unreadMessageId && !unreadSeenRef.current) {
      unreadSeenRef.current = true;
      onUnreadSeen();
    }
  }

  function jumpToLatest() {
    const scroller = scrollRef.current;
    if (!scroller) return;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    scroller.scrollTo({ top: scroller.scrollHeight, behavior: reducedMotion ? "auto" : "smooth" });
    pinnedToLatestRef.current = true;
    setLatestBelow(false);
    if (unreadMessageId && !unreadSeenRef.current) {
      unreadSeenRef.current = true;
      onUnreadSeen();
    }
  }

  return (
    <section className="relative flex h-full min-h-0 flex-col" aria-label={`Conversation with ${name}`}>
      <p aria-live="polite" className="sr-only" role="status">{streamAnnouncement}</p>
      <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-12 bg-gradient-to-b from-[color:var(--color-canvas)] to-transparent" />

      <div className="relative z-20 mx-auto flex w-full max-w-[var(--measure-chat)] justify-center gap-2 px-4 pt-3">
        <button
          aria-controls="conversation-context"
          aria-expanded={contextOpen}
          className="group flex min-h-11 min-w-0 flex-1 items-center gap-2 rounded-[var(--radius-md)] border border-[color:var(--color-border)] bg-[color:var(--color-surface)] px-3 py-1.5 text-xs text-[color:var(--color-text-muted)] transition hover:border-[color:var(--color-border-strong)] hover:text-[color:var(--color-text)] sm:max-w-[32rem] sm:flex-none"
          onClick={() => {
            setThreadsOpen(false);
            setContextOpen((current) => !current);
          }}
          type="button"
        >
          <Icon className="h-3.5 w-3.5 text-[color:var(--color-accent)]" name={privacyMode === "private" ? "lock" : "sparkles"} />
          <span className="truncate">
            {privacyMode === "private"
              ? "A private moment"
              : scenarioMode === "custom"
                ? scenarioText
                : characterScenario || "Your shared space"}
          </span>
          <Icon className={`h-3 w-3 transition ${contextOpen ? "rotate-180" : ""}`} name="chevron-down" />
        </button>
        <button
          aria-controls="living-threads-popover"
          aria-expanded={threadsOpen}
          className={`group flex min-h-11 shrink-0 items-center gap-2 rounded-[var(--radius-md)] border px-3 py-1.5 text-xs transition ${
            threadsOpen
              ? "border-[color:var(--color-accent)]/30 bg-[color:var(--color-surface-active)] text-[color:var(--color-accent-soft)]"
              : "border-[color:var(--color-border)] bg-[color:var(--color-surface)] text-[color:var(--color-text-muted)] hover:border-[color:var(--color-border-strong)] hover:text-[color:var(--color-text)]"
          }`}
          onClick={() => {
            setContextOpen(false);
            setThreadsOpen((current) => !current);
          }}
          type="button"
        >
          <Icon className="h-3.5 w-3.5 text-[color:var(--color-accent)]" name="moon" />
          <span>{openThreadCount > 0 ? `${openThreadCount} unfolding` : "Clear horizon"}</span>
        </button>
      </div>

      {contextOpen ? (
        <ConversationContext
          busy={busy}
          characterScenario={characterScenario}
          editableTitle={editableTitle}
          onClose={() => setContextOpen(false)}
          onResetScenario={onResetScenario}
          onSaveScenario={onSaveScenario}
          onSaveTitle={onSaveTitle}
          onSetPrivacyMode={onSetPrivacyMode}
          privacyMode={privacyMode}
          scenarioDraft={scenarioDraft}
          scenarioMode={scenarioMode}
          setEditableTitle={setEditableTitle}
          setScenarioDraft={setScenarioDraft}
        />
      ) : null}

      {threadsOpen ? (
        <LivingThreadsPopover
          actionId={threadActionId}
          draft={threadDraft}
          privacyMode={privacyMode}
          setDraft={setThreadDraft}
          threads={continuityThreads}
          onAdd={onAddContinuityThread}
          onClose={() => setThreadsOpen(false)}
          onDelete={onDeleteContinuityThread}
          onReopen={onReopenContinuityThread}
          onResolve={onResolveContinuityThread}
          onReturn={(thread) => {
            setDraft(`Can we come back to this: ${thread.content}`);
            setThreadsOpen(false);
            window.requestAnimationFrame(() => composerRef.current?.focus());
          }}
        />
      ) : null}

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-8 pt-6 sm:px-8 lg:px-12" onScroll={handleScroll} ref={scrollRef} role="log" aria-live="off" aria-relevant="additions">
        <div className="mx-auto flex min-h-full w-full max-w-[var(--measure-chat)] flex-col justify-end">
          {loading ? (
            <ConversationSkeleton />
          ) : visibleMessages.length === 0 && !streamPhase ? (
            <FirstConversation
              characterName={name}
              greeting={greeting}
              theme={characterTheme(character)}
              onChoosePrompt={choosePrompt}
            />
          ) : (
            <div className="space-y-7 py-8 sm:space-y-9">
              {visibleMessages.map((message, index) => (
                <Fragment key={message.id}>
                  {message.id === unreadMessageId ? <UnreadDivider /> : null}
                  <MessageTurn
                    canRemember={canRememberMessage(message, memoryCapturePolicy, privacyMode)}
                    editing={editingMessageId === message.id}
                    isLatestUser={message.id === latestUserMessageId}
                    message={message}
                    remembered={rememberedIds.has(message.id)}
                    remembering={rememberingMessageId === message.id}
                    showDate={shouldShowDate(visibleMessages[index - 1], message)}
                    onCancelEdit={onCancelEdit}
                    onDelete={onDelete}
                    onEdit={onEdit}
                    onRemember={onRemember}
                    onReroll={onReroll}
                  />
                </Fragment>
              ))}

              {pendingOutgoingContent ? (
                <PendingUserTurn content={pendingOutgoingContent} />
              ) : null}

              {streamPhase ? (
                <StreamingTurn
                  characterName={name}
                  content={streamingContent}
                  phase={streamPhase}
                />
              ) : null}

              {failedTurn && !streamPhase ? (
                <FailedTurn failure={failedTurn} onRetry={onRetryFailed} />
              ) : null}
            </div>
          )}
        </div>
      </div>

      {latestBelow && !loading ? (
        <button
          className="absolute bottom-[8.65rem] right-4 z-40 flex min-h-11 items-center gap-2 rounded-[var(--radius-md)] border border-[color:var(--color-border-strong)] bg-[color:var(--color-surface-raised)] px-3.5 text-xs text-[color:var(--color-text-soft)] shadow-[var(--shadow-raised)] transition hover:text-[color:var(--color-text)] sm:right-7"
          onClick={jumpToLatest}
          type="button"
        >
          <Icon className="h-3.5 w-3.5 rotate-180 text-[color:var(--color-accent)]" name="arrow-up" />
          {unreadMessageId ? "Latest unread" : "Return to latest"}
        </button>
      ) : null}

      <div className="safe-area-composer relative z-30 bg-gradient-to-t from-[color:var(--color-canvas)] via-[color:var(--color-canvas)] to-transparent px-3 pt-3 sm:px-6 sm:pt-5">
        <div className="mx-auto w-full max-w-[var(--measure-chat)]">
          <Feedback error={error} notice={notice} />

          {!browserOnline ? (
            <div className="mb-2 flex items-start gap-2 rounded-[var(--radius-md)] border border-[color:var(--color-border)] bg-[var(--color-surface)]/95 px-4 py-3 text-xs leading-5 text-[var(--color-text-muted)]" role="status">
              <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--color-accent-soft)]" name="clock" />
              <span>You’re offline. Keep writing—your draft stays here, and sending returns with the connection.</span>
            </div>
          ) : null}

          {privateTurn || privacyMode === "private" ? (
            <div className="mb-2 flex items-center justify-center gap-2 text-[0.68rem] text-[var(--color-text-muted)]">
              <Icon className="h-3.5 w-3.5" name="lock" />
              <span>
                {privacyMode === "private"
                  ? "No memory, moments, relationship changes, or notes later"
                  : "This turn won’t shape memory, moments, your bond, or notes later"}
              </span>
            </div>
          ) : null}

          <form className="relative rounded-[var(--radius-lg)] border border-[color:var(--color-border-strong)] bg-[color:var(--color-surface-raised)] p-2 shadow-[var(--shadow-raised)] transition focus-within:border-[color:var(--color-accent)]/45" onSubmit={onSubmit}>
            <textarea
              aria-label={editingMessageId ? "Revise your message" : `Message ${name}`}
              className="block max-h-40 min-h-[3rem] w-full resize-none overflow-y-auto bg-transparent px-3 pb-1 pt-2 text-[0.95rem] leading-6 text-[color:var(--color-text)] outline-none placeholder:text-[color:var(--color-text-faint)] sm:px-4"
              disabled={sending || busy}
              maxLength={6000}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={submitOnEnter}
              placeholder={editingMessageId ? "Change what you said…" : `Say something to ${name}…`}
              ref={composerRef}
              rows={1}
              value={draft}
            />

            <div className="mt-1 flex items-center justify-between gap-2 px-1 pb-1">
              <div className="relative flex items-center gap-1">
                <IconButton
                  aria-controls="composer-actions"
                  aria-expanded={toolsOpen}
                  className="h-11 w-11 border-transparent bg-transparent"
                  icon="plus"
                  label="Conversation actions"
                  onClick={() => setToolsOpen((current) => !current)}
                />
                {contentMode === "adult" ? (
                  <span className="ml-1 rounded-full border border-[var(--color-accent)]/20 bg-[var(--color-accent)]/[0.06] px-2 py-1 text-[0.65rem] text-[var(--color-accent-soft)]">consent mode</span>
                ) : null}

                {toolsOpen ? (
                  <div aria-label="Conversation actions" className="glass-surface absolute bottom-12 left-0 z-50 w-64 rounded-[var(--radius-md)] p-2 shadow-veil" id="composer-actions">
                    <ComposerAction
                      detail="Keep this single exchange outside memory"
                      icon="lock"
                      label={privateTurn ? "Return to shared memory" : "Make this turn private"}
                      onClick={() => {
                        setPrivateTurn(!privateTurn);
                        setToolsOpen(false);
                      }}
                    />
                    <ComposerAction
                      detail="Visit the things held onto over time"
                      icon="bookmark"
                      label="Open your memories"
                      onClick={() => {
                        onOpenMemories();
                        setToolsOpen(false);
                      }}
                    />
                  </div>
                ) : null}
              </div>

              <div className="flex items-center gap-2">
                {editingMessageId ? (
                  <button className="min-h-11 px-2 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text)]" onClick={onCancelEdit} type="button">Cancel edit</button>
                ) : null}
                <button
                  aria-label={sending ? "Stop response" : editingMessageId ? "Save revised message" : "Send message"}
                  className={`grid h-11 w-11 place-items-center rounded-[var(--radius-md)] transition disabled:cursor-not-allowed disabled:bg-[color:var(--color-surface-hover)] disabled:text-[color:var(--color-text-faint)] ${sending ? "bg-[color:var(--color-accent-deep)] text-[color:var(--color-text)] hover:bg-[color:var(--color-accent)]" : "bg-[color:var(--color-text)] text-[color:var(--color-accent-ink)] hover:bg-[color:var(--color-text-strong)]"}`}
                  disabled={!sending && (!browserOnline || busy || !draft.trim())}
                  onClick={sending ? onStop : undefined}
                  type={sending ? "button" : "submit"}
                >
                  <Icon className="h-4 w-4" name={sending ? "stop" : "arrow-up"} />
                </button>
              </div>
            </div>
          </form>
          <p className="keyboard-hint mt-2 text-center text-[0.62rem] text-[var(--color-text-faint)]">
            Enter to send · Shift + Enter for a new line
          </p>
        </div>
      </div>
    </section>
  );
}

function FirstConversation({
  characterName,
  greeting,
  theme,
  onChoosePrompt
}: {
  characterName: string;
  greeting: string;
  theme: string;
  onChoosePrompt: (prompt: string) => void;
}) {
  const prompts = [
    "Tell me how you want us to begin.",
    "I want somewhere quiet to land tonight.",
    "Ask me something you’ll remember."
  ];
  return (
    <div className="flex min-h-[34rem] flex-col items-center justify-center py-12 text-center reveal-up">
      <CompanionPortrait name={characterName} size="large" theme={theme} />
      <p className="mt-8 eidolon-eyebrow">Your first moment</p>
      <h2 className="mt-4 max-w-xl font-eidolon-display text-3xl leading-[1.2] text-[color:var(--color-text)] sm:text-4xl">
        “{greeting}”
      </h2>
      <p className="mt-5 max-w-md text-sm leading-6 text-[color:var(--color-text-muted)]">
        There is no history to perform here. Start with what feels true, and let the rest grow slowly.
      </p>
      <div className="mt-8 grid w-full max-w-xl border-y border-[color:var(--color-border)] sm:grid-cols-3">
        {prompts.map((prompt) => (
          <button
            className="min-h-14 border-b border-[color:var(--color-border)] px-4 py-2 text-xs leading-5 text-[color:var(--color-text-muted)] transition last:border-b-0 hover:bg-[color:var(--color-surface-hover)] hover:text-[color:var(--color-text)] sm:border-b-0 sm:border-r sm:last:border-r-0"
            key={prompt}
            onClick={() => onChoosePrompt(prompt)}
            type="button"
          >
            {prompt}
          </button>
        ))}
      </div>
    </div>
  );
}

function ConversationSkeleton() {
  return (
    <div aria-busy="true" className="w-full space-y-9 py-10" role="status">
      <span className="sr-only">Opening this conversation</span>
      <div className="mr-auto w-[72%] space-y-3">
        <span className="block h-3 w-24 animate-pulse rounded-full bg-[color:var(--color-surface-hover)]" />
        <span className="block h-4 w-full animate-pulse rounded-full bg-[color:var(--color-surface-hover)]" />
        <span className="block h-4 w-[84%] animate-pulse rounded-full bg-[color:var(--color-surface-hover)]" />
      </div>
      <div className="ml-auto w-[58%] rounded-[var(--radius-lg)] rounded-br-md bg-[color:var(--color-surface-quiet)] p-5">
        <span className="block h-3 w-full animate-pulse rounded-full bg-[color:var(--color-surface-hover)]" />
        <span className="mt-3 block h-3 w-[68%] animate-pulse rounded-full bg-[color:var(--color-surface-hover)]" />
      </div>
      <div className="mr-auto w-[80%] space-y-3">
        <span className="block h-4 w-full animate-pulse rounded-full bg-[color:var(--color-surface-hover)]" />
        <span className="block h-4 w-[91%] animate-pulse rounded-full bg-[color:var(--color-surface-hover)]" />
        <span className="block h-4 w-[63%] animate-pulse rounded-full bg-[color:var(--color-surface-quiet)]" />
      </div>
    </div>
  );
}

function MessageTurn({
  message,
  showDate,
  isLatestUser,
  editing,
  remembered,
  remembering,
  canRemember,
  onCancelEdit,
  onEdit,
  onReroll,
  onRemember,
  onDelete
}: {
  message: Message;
  showDate: boolean;
  isLatestUser: boolean;
  editing: boolean;
  remembered: boolean;
  remembering: boolean;
  canRemember: boolean;
  onCancelEdit: () => void;
  onEdit: (message: Message) => void;
  onReroll: (message: Message) => void;
  onRemember: (message: Message) => void;
  onDelete: (message: Message) => void;
}) {
  if (message.role === "system") {
    return (
      <div className="message-enter flex items-center justify-center gap-3 py-2 text-center text-[0.68rem] text-[var(--color-text-faint)]">
        <span className="h-px w-8 bg-[color:var(--color-surface-hover)]" />
        <span>{humanSystemEvent(message)}</span>
        <span className="h-px w-8 bg-[color:var(--color-surface-hover)]" />
      </div>
    );
  }
  const fromUser = message.role === "user";
  const proactive = message.metadata_json.proactive === true;
  return (
    <article
      className={`message-enter group outline-none ${fromUser ? "ml-auto max-w-[92%] sm:max-w-[76%]" : "mr-auto w-full max-w-[94%]"}`}
      id={`message-${message.id}`}
      tabIndex={-1}
    >
      {showDate ? (
        <p className="mb-8 text-center text-[0.65rem] uppercase tracking-[0.16em] text-[var(--color-text-faint)]">{formatDay(message.created_at)}</p>
      ) : null}
      {proactive ? (
        <p className="mb-2 flex items-center gap-2 text-[0.67rem] uppercase tracking-[0.14em] text-[var(--color-accent)]"><Icon className="h-3.5 w-3.5" name="moon" /> {message.metadata_json.initiative_kind === "reminder" ? "A reminder you asked for" : `Companion note${message.metadata_json.proactive_origin ? ` · ${message.metadata_json.proactive_origin.replaceAll("_", " ")}` : ""}`}</p>
      ) : null}
      <div className={fromUser ? "border-r-2 border-[color:var(--color-accent)] bg-[color:var(--color-surface-quiet)] px-4 py-3 text-[0.95rem] leading-7 text-[color:var(--color-text-soft)] sm:px-5" : "pr-2 font-eidolon-display text-[1.14rem] leading-[1.72] text-[color:var(--color-text)] sm:text-[1.22rem]"}>
        <MessageContent content={message.content} />
      </div>
      <div className={`mt-2 flex min-h-7 items-center gap-1 text-[var(--color-text-faint)] transition sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100 ${fromUser ? "justify-end" : "justify-start"}`}>
        <span className="mr-1 text-[0.62rem]">{formatTime(message.created_at)}</span>
        {fromUser && isLatestUser ? (
          <MiniAction icon="edit" label={editing ? "Cancel revision" : "Revise message"} onClick={() => editing ? onCancelEdit() : onEdit(message)} />
        ) : null}
        {!fromUser ? <MiniAction icon="sparkles" label="Ask for another response" onClick={() => onReroll(message)} /> : null}
        {canRemember ? (
          <MiniAction
            active={remembered}
            disabled={remembered || remembering}
            icon="bookmark"
            label={remembered ? "Held in memory" : remembering ? "Holding this memory" : "Remember this"}
            onClick={() => onRemember(message)}
          />
        ) : null}
        <MiniAction icon="trash" label="Remove this message" onClick={() => onDelete(message)} />
      </div>
      {remembered ? (
        <p className={`mt-1 flex items-center gap-1.5 text-[0.65rem] text-[var(--color-accent-soft)] ${fromUser ? "justify-end" : ""}`}><Icon className="h-3 w-3" name="bookmark" /> Held close</p>
      ) : null}
      {!fromUser ? (
        <ContinuityMark receipt={message.metadata_json.continuity_receipt} />
      ) : null}
    </article>
  );
}

function StreamingTurn({ characterName, content, phase }: { characterName: string; content: string; phase: StreamPhase }) {
  const waiting = !content.trim();
  return (
    <article aria-live="off" className="message-enter mr-auto w-full max-w-[92%] pr-2" aria-label={`${characterName} is responding`}>
      {waiting ? (
        <div className="flex items-center gap-3 text-sm text-[var(--color-text-muted)]">
          <span>{phase === "connecting" ? `${characterName} is here` : `${characterName} is thinking`}</span>
          <TypingMark />
        </div>
      ) : (
        <div className="font-eidolon-display text-[1.14rem] leading-[1.72] text-[color:var(--color-text)] sm:text-[1.22rem]"><MessageContent content={content} streaming /></div>
      )}
    </article>
  );
}

function PendingUserTurn({ content }: { content: string }) {
  return (
    <article
      aria-label="Your message is being accepted"
      className="message-enter ml-auto w-full max-w-[88%] pl-5 text-right opacity-75"
    >
      <p className="whitespace-pre-wrap text-[0.96rem] leading-7 text-[var(--color-text-soft)]">
        {content}
      </p>
      <p className="mt-1 text-[0.62rem] uppercase tracking-[0.12em] text-[var(--color-text-faint)]">
        Sending
      </p>
    </article>
  );
}

function FailedTurn({
  failure,
  onRetry
}: {
  failure: StreamFailure;
  onRetry: () => void;
}) {
  return (
    <div className="message-enter mr-auto w-full max-w-[92%] rounded-[var(--radius-md)] border border-[var(--color-accent)]/20 bg-[var(--color-accent)]/[0.055] px-4 py-3 text-sm text-[var(--color-text-soft)]">
      <p>{failure.detail}</p>
      <div className="mt-3 flex items-center gap-3">
        {failure.retryable ? (
          <button
            className="min-h-11 rounded-[var(--radius-md)] border border-[var(--color-accent)]/30 px-3 py-1.5 text-xs text-[var(--color-accent-soft)] transition hover:bg-[var(--color-accent)]/10"
            onClick={onRetry}
            type="button"
          >
            Retry response
          </button>
        ) : null}
        <span className="text-[0.68rem] text-[var(--color-text-faint)]">
          Your message is still saved.
        </span>
      </div>
    </div>
  );
}

function TypingMark() {
  return (
    <span className="flex items-center gap-1" aria-hidden="true">
      <span className="typing-dot h-1 w-1 rounded-full bg-current" />
      <span className="typing-dot h-1 w-1 rounded-full bg-current" />
      <span className="typing-dot h-1 w-1 rounded-full bg-current" />
    </span>
  );
}

function UnreadDivider() {
  return (
    <div className="flex items-center gap-3 py-2" data-unread-divider role="separator">
      <span className="h-px flex-1 bg-[color:var(--color-border-strong)]" />
      <span className="text-[0.63rem] font-medium uppercase tracking-[0.16em] text-[color:var(--color-accent-soft)]">New since you were here</span>
      <span className="h-px flex-1 bg-[color:var(--color-border-strong)]" />
    </div>
  );
}

function ContinuityMark({ receipt }: { receipt: ContinuityReceipt | undefined }) {
  if (!receipt) {
    return null;
  }
  if (receipt.state === "pending") {
    return (
      <p className="continuity-listening mt-1.5 flex items-center gap-2 text-[0.65rem] text-[var(--color-text-muted)]">
        <span aria-hidden="true" className="h-1 w-1 rounded-full bg-[var(--color-accent)]" />
        Listening for what lasts
      </p>
    );
  }
  if (receipt.state !== "ready" || receipt.change_labels.length === 0) {
    return null;
  }
  const phrases = [
    receipt.change_labels.includes("corrected") ? "Understanding updated" : null,
    receipt.change_labels.some((label) => label === "remembered" || label === "reinforced")
      ? "Something carried forward"
      : null,
    receipt.change_labels.includes("moment") ? "A shared moment took shape" : null,
    receipt.change_labels.includes("relationship") ? "The rhythm between you shifted" : null
  ].filter((value): value is string => value !== null);
  return (
    <p className="mt-1.5 flex items-center gap-1.5 text-[0.65rem] text-[var(--color-accent)]">
      <Icon className="h-3 w-3" name="sparkles" />
      {phrases.slice(0, 2).join(" · ")}
    </p>
  );
}

function MiniAction({ icon, label, active = false, disabled = false, onClick }: { icon: "bookmark" | "edit" | "sparkles" | "trash"; label: string; active?: boolean; disabled?: boolean; onClick: () => void }) {
  return (
    <button
      aria-label={label}
      className={`grid h-11 w-11 place-items-center rounded-full transition hover:bg-[color:var(--color-surface-hover)] hover:text-[var(--color-text-soft)] disabled:cursor-default ${active ? "text-[var(--color-accent)]" : ""}`}
      disabled={disabled}
      onClick={onClick}
      title={label}
      type="button"
    ><Icon className="h-3.5 w-3.5" name={icon} /></button>
  );
}

function ComposerAction({ icon, label, detail, onClick }: { icon: "bookmark" | "lock" | "moon"; label: string; detail: string; onClick: () => void }) {
  return (
    <button className="flex min-h-11 w-full items-start gap-3 rounded-[var(--radius-sm)] px-3 py-2.5 text-left transition hover:bg-[color:var(--color-surface-hover)]" onClick={onClick} type="button">
      <Icon className="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-accent)]" name={icon} />
      <span><span className="block text-sm text-[var(--color-text-soft)]">{label}</span><span className="mt-0.5 block text-[0.68rem] leading-4 text-[var(--color-text-faint)]">{detail}</span></span>
    </button>
  );
}

function ConversationContext({
  editableTitle,
  setEditableTitle,
  scenarioMode,
  scenarioDraft,
  setScenarioDraft,
  characterScenario,
  privacyMode,
  busy,
  onSaveTitle,
  onSaveScenario,
  onResetScenario,
  onSetPrivacyMode,
  onClose
}: {
  editableTitle: string;
  setEditableTitle: (value: string) => void;
  scenarioMode: ConversationScenarioMode;
  scenarioDraft: string;
  setScenarioDraft: (value: string) => void;
  characterScenario: string;
  privacyMode: ConversationPrivacyMode;
  busy: boolean;
  onSaveTitle: () => void;
  onSaveScenario: () => void;
  onResetScenario: () => void;
  onSetPrivacyMode: (privacyMode: ConversationPrivacyMode) => void;
  onClose: () => void;
}) {
  return (
    <div className="absolute inset-x-3 top-14 z-50 mx-auto max-w-xl rounded-[var(--radius-lg)] glass-surface p-5 shadow-veil sm:inset-x-8 sm:p-6" id="conversation-context">
      <div className="flex items-start justify-between gap-4">
        <div><p className="text-xs uppercase tracking-[0.18em] text-[var(--color-text-muted)]">This conversation</p><h2 className="mt-2 font-eidolon-display text-2xl">Set the feeling of the room</h2></div>
        <IconButton icon="close" label="Close conversation options" onClick={onClose} />
      </div>
      <div className="mt-6 space-y-5">
        <label className="block text-sm text-[var(--color-text-soft)]">A name for this chapter
          <div className="mt-2 flex gap-2"><input className={fieldClass} maxLength={200} onChange={(event) => setEditableTitle(event.target.value)} value={editableTitle} /><QuietButton disabled={busy} onClick={onSaveTitle}>Save</QuietButton></div>
        </label>
        <label className="block text-sm text-[var(--color-text-soft)]">Shared setting
          <textarea className={`${fieldClass} mt-2 min-h-24 resize-none`} maxLength={1200} onChange={(event) => setScenarioDraft(event.target.value)} placeholder={characterScenario || "A quiet place, a particular hour, the feeling between you…"} value={scenarioDraft} />
        </label>
        <div className="flex flex-wrap gap-2">
          <PrimaryButton disabled={busy || !scenarioDraft.trim()} onClick={onSaveScenario}>Set this scene</PrimaryButton>
          {scenarioMode === "custom" ? <QuietButton disabled={busy} onClick={onResetScenario}>Return to your usual place</QuietButton> : null}
        </div>
        <div className="border-t border-[color:var(--color-border)] pt-4">
          <button className="flex min-h-11 w-full items-center justify-between gap-4 text-left" disabled={busy} onClick={() => onSetPrivacyMode(privacyMode === "private" ? "normal" : "private")} type="button">
            <span><span className="block text-sm text-[var(--color-text-soft)]">Keep this conversation separate</span><span className="mt-1 block text-xs leading-5 text-[var(--color-text-faint)]">Messages remain in your history, but won’t shape memory, moments, or the relationship.</span></span>
            <span className={`relative h-6 w-11 shrink-0 rounded-full border transition ${privacyMode === "private" ? "border-[var(--color-accent)]/60 bg-[var(--color-accent)]" : "border-[color:var(--color-border)] bg-[color:var(--color-surface-hover)]"}`}><span className={`absolute left-1 top-1 h-4 w-4 rounded-full transition ${privacyMode === "private" ? "translate-x-5 bg-[var(--color-text-strong)]" : "bg-[var(--color-text-muted)]"}`} /></span>
          </button>
        </div>
      </div>
    </div>
  );
}

function canRememberMessage(message: Message, policy: MemoryCapturePolicy, privacyMode: ConversationPrivacyMode): boolean {
  if (privacyMode === "private" || message.metadata_json.privacy_mode === "private") {
    return false;
  }
  return message.metadata_json.content_mode === "adult" ? policy.adultEnabled : policy.standardEnabled;
}

function shouldShowDate(previous: Message | undefined, current: Message): boolean {
  if (!previous) {
    return true;
  }
  return new Date(previous.created_at).toDateString() !== new Date(current.created_at).toDateString();
}

function formatDay(value: string): string {
  const date = new Date(value);
  const today = new Date();
  if (date.toDateString() === today.toDateString()) {
    return "Today";
  }
  return new Intl.DateTimeFormat(undefined, { weekday: "long", month: "long", day: "numeric" }).format(date);
}

function formatTime(value: string): string {
  return new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(new Date(value));
}

function humanSystemEvent(message: Message): string {
  const type = message.metadata_json.event_type;
  if (type === "privacy_changed") {
    return message.content.toLowerCase().includes("private") ? "This moment became private" : "Shared memory returned";
  }
  if (type === "scenario_changed") {
    return "The feeling of the room shifted";
  }
  return message.metadata_json.event_label || message.content;
}

function characterTheme(character: Character | null): string {
  const value = character?.boundaries_json.visual_theme;
  return typeof value === "string" ? value : "";
}

function isNearLatest(scroller: HTMLElement): boolean {
  return scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 120;
}

function readScrollPosition(conversationId: string): number | null {
  try {
    const value = window.sessionStorage.getItem(`eidolon:scroll:${conversationId}`);
    if (value === null) return null;
    const parsed = Number.parseFloat(value);
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
  } catch {
    return null;
  }
}

function saveScrollPosition(conversationId: string, position: number) {
  try {
    window.sessionStorage.setItem(`eidolon:scroll:${conversationId}`, String(Math.max(0, position)));
  } catch {
    // Scroll restoration is an enhancement; conversation state remains server-owned.
  }
}
