"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { AuthScreen } from "./eidolon/auth-screen";
import { authoredCharacterDraft } from "./eidolon/character-builder-model";
import { ChatSurface } from "./eidolon/chat-surface";
import { relationshipPhase } from "./eidolon/cognition";
import {
  ConfirmationDialog,
  type ConfirmationRequest
} from "./eidolon/confirmation-dialog";
import {
  characterMemoryCapturePolicy,
  characterScenarioPreset,
  conversationCustomScenario,
  conversationScenarioMode,
  memorySourceMessageIds
} from "./eidolon/controller-utils";
import { ConversationLibrary } from "./eidolon/conversation-library";
import {
  CompanionPortrait,
  EidolonWordmark,
  Feedback,
  PageHeading
} from "./eidolon/experience-primitives";
import { Icon, type IconName } from "./eidolon/icons";
import { LivingThreadsStory } from "./eidolon/living-threads";
import { MemoryArchive } from "./eidolon/memory-archive";
import { MomentsJournal } from "./eidolon/moments-journal";
import { OnboardingExperience } from "./eidolon/onboarding-experience";
import { fetchProactiveInbox, ProactiveInbox } from "./eidolon/proactive-inbox";
import { RelationshipExperience } from "./eidolon/relationship-experience";
import { SettingsExperience } from "./eidolon/settings-experience";
import type {
  Character,
  CharacterDraft,
  ContinuityThread,
  Conversation,
  ConversationPrivacyMode,
  Journal,
  MemoryItem,
  Message,
  ProactiveInboxItem,
  RelationshipMetric
} from "./eidolon/types";
import { useEidolonController } from "./eidolon/use-eidolon-controller";

type AppView = "conversation" | "chronicle" | "settings";
type ChronicleSection = "letters" | "memories" | "moments" | "relationship" | "threads";
type ScrollView = AppView | `chronicle:${ChronicleSection}`;

const destinations: Array<{ id: AppView; icon: IconName; label: string }> = [
  { id: "conversation", icon: "message", label: "Conversation" },
  { id: "chronicle", icon: "book", label: "Chronicle" },
  { id: "settings", icon: "settings", label: "Settings" }
];

const chronicleSections: Array<{
  id: ChronicleSection;
  icon: IconName;
  label: string;
}> = [
  { id: "letters", icon: "moon", label: "Letters" },
  { id: "memories", icon: "bookmark", label: "Memories" },
  { id: "moments", icon: "book", label: "Moments" },
  { id: "relationship", icon: "heart", label: "Relationship" },
  { id: "threads", icon: "sparkles", label: "Threads" }
];

export function EidolonApp() {
  const { state, actions } = useEidolonController();
  const activeCharacterId = state.activeCharacter?.id;
  const [view, setView] = useState<AppView>("conversation");
  const [chronicleSection, setChronicleSection] =
    useState<ChronicleSection>("letters");
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [librarySelectionBusy, setLibrarySelectionBusy] = useState(false);
  const [completedOnboardingKey, setCompletedOnboardingKey] = useState<string | null>(null);
  const [creatingCompanion, setCreatingCompanion] = useState(false);
  const [confirmation, setConfirmation] = useState<ConfirmationRequest | null>(null);
  const [inboxUnread, setInboxUnread] = useState<{
    characterId: string;
    count: number;
  } | null>(null);
  const [unreadEntry, setUnreadEntry] = useState<{
    conversationId: string;
    after: string;
  } | null>(null);
  const contentScrollRef = useRef<HTMLDivElement | null>(null);
  const viewScrollPositions = useRef<Partial<Record<ScrollView, number>>>({});
  const onboardingStorageKey =
    state.user && state.activeCharacter && state.activeConversation
      ? `eidolon:onboarding:${state.user.id}:${state.activeCharacter.id}`
      : null;
  const onboardingKey =
    onboardingStorageKey &&
    state.characters.length === 1 &&
    state.sortedMessages.length === 0 &&
    state.activeCharacter?.name === "Eidolon" &&
    completedOnboardingKey !== onboardingStorageKey &&
    (typeof window === "undefined" ||
      window.localStorage.getItem(onboardingStorageKey) !== "complete")
      ? onboardingStorageKey
      : null;

  const closeLibrary = useCallback(() => setLibraryOpen(false), []);
  const updateInboxUnread = useCallback((count: number) => {
    if (activeCharacterId) setInboxUnread({ characterId: activeCharacterId, count });
  }, [activeCharacterId]);

  useEffect(() => {
    if (view === "conversation") return;
    const scrollKey = scrollViewKey(view, chronicleSection);
    const frame = window.requestAnimationFrame(() => {
      const scroller = contentScrollRef.current;
      if (scroller) scroller.scrollTop = viewScrollPositions.current[scrollKey] ?? 0;
    });
    return () => window.cancelAnimationFrame(frame);
  }, [chronicleSection, view]);

  useEffect(() => {
    if (!state.token || !activeCharacterId) {
      return;
    }
    let active = true;
    void fetchProactiveInbox(state.token, activeCharacterId)
      .then((items) => {
        if (active) {
          setInboxUnread({
            characterId: activeCharacterId,
            count: items.filter((item) => item.state === "delivered").length
          });
        }
      })
      .catch(() => {
        // Conversation unread state remains available if this secondary inbox refresh fails.
      });
    return () => {
      active = false;
    };
  }, [activeCharacterId, state.token]);

  if (!state.sessionReady) {
    return <SessionOpening />;
  }

  if (!state.user || !state.token || state.authStage === "opening") {
    return (
      <AuthScreen
        authMode={state.authMode}
        authStage={state.authStage}
        busy={state.busy}
        displayName={state.displayName}
        email={state.email}
        error={state.error}
        notice={state.notice}
        password={state.password}
        setDisplayName={actions.setDisplayName}
        setEmail={actions.setEmail}
        setPassword={actions.setPassword}
        onModeChange={actions.changeAuthMode}
        onSubmit={actions.handleAuth}
      />
    );
  }

  const currentUser = state.user;
  const characterName = state.activeCharacter?.name ?? "Eidolon";
  const currentInboxUnread =
    inboxUnread && inboxUnread.characterId === activeCharacterId ? inboxUnread.count : 0;
  const rememberedMessageIds = state.memories.flatMap(memorySourceMessageIds);
  const experienceError = state.error ?? state.sideStateError;
  const activeUnreadAfter =
    unreadEntry && unreadEntry.conversationId === state.activeConversation?.id
      ? unreadEntry.after
      : null;
  const interactionBusy =
    state.busy ||
    state.sending ||
    state.scenarioSaving ||
    state.messageMutating ||
    state.characterMutating ||
    state.conversationCreating ||
    state.conversationProvisioning ||
    state.conversationDeleting ||
    state.conversationSwitchingId !== null ||
    state.memoryMutating ||
    state.journalMutating ||
    state.threadMutating ||
    state.accountMutating ||
    state.conversationMutating;

  function preserveViewScroll() {
    if (view !== "conversation" && contentScrollRef.current) {
      viewScrollPositions.current[scrollViewKey(view, chronicleSection)] =
        contentScrollRef.current.scrollTop;
    }
  }

  function navigate(nextView: AppView) {
    preserveViewScroll();
    setView(nextView);
    setLibraryOpen(false);
  }

  function openChronicle(section: ChronicleSection) {
    preserveViewScroll();
    setChronicleSection(section);
    setView("chronicle");
    setLibraryOpen(false);
  }

  async function openCharacter(character: Character) {
    if (librarySelectionBusy) return;
    const knownConversation = state.conversations.find(
      (conversation) => conversation.character_id === character.id
    );
    const unread =
      knownConversation && knownConversation.unread_count > 0
        ? {
            conversationId: knownConversation.id,
            after: knownConversation.last_read_at
          }
        : null;
    const previousUnreadEntry = unreadEntry;
    setUnreadEntry(unread);
    setLibrarySelectionBusy(true);
    try {
      if (await actions.selectCharacter(character)) {
        setView("conversation");
        setLibraryOpen(false);
      } else {
        setUnreadEntry(previousUnreadEntry);
      }
    } finally {
      setLibrarySelectionBusy(false);
    }
  }

  async function openConversation(conversation: Conversation) {
    if (librarySelectionBusy) return;
    const unread =
      conversation.unread_count > 0
        ? { conversationId: conversation.id, after: conversation.last_read_at }
        : null;
    const previousUnreadEntry = unreadEntry;
    setUnreadEntry(unread);
    setLibrarySelectionBusy(true);
    try {
      if (await actions.selectConversation(conversation)) {
        setView("conversation");
        setLibraryOpen(false);
      } else {
        setUnreadEntry(previousUnreadEntry);
      }
    } finally {
      setLibrarySelectionBusy(false);
    }
  }

  async function returnToProactiveNote(item: ProactiveInboxItem) {
    if (!item.conversation_id) return;
    const conversation = state.conversations.find(
      (candidate) => candidate.id === item.conversation_id
    );
    if (!conversation || !(await actions.selectConversation(conversation))) return;
    setUnreadEntry(null);
    setView("conversation");
    if (item.message_id) {
      window.setTimeout(() => {
        document.getElementById(`message-${item.message_id}`)?.scrollIntoView({
          behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "auto"
            : "smooth",
          block: "center"
        });
      }, 120);
    }
  }

  async function createConversation() {
    if (await actions.createConversationForCurrentCharacter("normal")) {
      setUnreadEntry(null);
      setView("conversation");
      setLibraryOpen(false);
    }
  }

  function openSearchResult(message: Message) {
    if (message.conversation_id !== state.activeConversation?.id) {
      return;
    }
    setView("conversation");
    setLibraryOpen(false);
    setUnreadEntry(null);
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        const target = document.getElementById(`message-${message.id}`);
        if (!target) return;
        const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        target.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth", block: "center" });
        target.focus({ preventScroll: true });
      });
    });
  }

  async function completeOnboarding(draft: CharacterDraft) {
    const previousName = state.activeCharacter?.name.trim() || "Eidolon";
    const currentTitle = state.activeConversation?.title?.trim() ?? "";
    const shouldRefreshDefaultTitle =
      !currentTitle ||
      currentTitle === "Chat with Eidolon" ||
      currentTitle === `Chat with ${previousName}`;
    const ok = await actions.saveCharacter(draft);
    if (!ok) {
      return { ok: false, error: "Those details could not be saved yet. Everything you wrote is still here." };
    }
    if (
      shouldRefreshDefaultTitle &&
      !(await actions.saveConversationTitle(`Chat with ${draft.name.trim()}`))
    ) {
      return {
        ok: false,
        error: `${draft.name.trim()} is saved, but the opening conversation title could not be refreshed. Try once more.`
      };
    }
    if (onboardingKey) {
      window.localStorage.setItem(onboardingKey, "complete");
    }
    setCompletedOnboardingKey(onboardingKey);
    setView("conversation");
    return { ok: true };
  }

  async function completeNewCompanion(draft: CharacterDraft) {
    const result = await actions.createCharacter(draft);
    if (!result.ok) {
      return { ok: false, error: result.error };
    }
    setCreatingCompanion(false);
    setView("conversation");
    setLibraryOpen(false);
    return { ok: true };
  }

  const companionTheme =
    typeof state.activeCharacter?.boundaries_json.visual_theme === "string"
      ? state.activeCharacter.boundaries_json.visual_theme
      : "ember";

  function confirmMessageDeletion(message: Message) {
    setConfirmation({
      title: message.role === "user" ? "Remove this turn?" : "Remove this reply?",
      detail:
        message.role === "user"
          ? "Your message, the companion reply that followed it, and continuity grounded in that turn will be removed."
          : "This reply will leave the conversation. Any continuity grounded in it will be reconciled by Eidolon.",
      actionLabel: message.role === "user" ? "Remove turn" : "Remove reply",
      onConfirm: () => actions.deleteMessage(message)
    });
  }

  function confirmMemoryDeletion(memory: MemoryItem) {
    setConfirmation({
      title: "Release this memory?",
      detail: "It will be removed permanently from this companion’s continuity and cannot be restored.",
      actionLabel: "Release memory",
      onConfirm: () => actions.deleteMemory(memory)
    });
  }

  function confirmJournalDeletion(journal: Journal) {
    setConfirmation({
      title: "Remove this reflection?",
      detail: "This reflection will leave your shared journal permanently.",
      actionLabel: "Remove reflection",
      onConfirm: () => actions.deleteJournal(journal)
    });
  }

  function confirmThreadDeletion(thread: ContinuityThread) {
    setConfirmation({
      title: "Release this thread?",
      detail: "It will no longer appear in your shared continuity and cannot be reopened.",
      actionLabel: "Release thread",
      onConfirm: () => actions.deleteContinuityThread(thread)
    });
  }

  function confirmAdultContinuityDeletion() {
    setConfirmation({
      title: "Remove intimate continuity?",
      detail: "Every adult-only memory and private moment for this companion will be erased. Your conversation messages will remain.",
      actionLabel: "Remove continuity",
      onConfirm: actions.clearAdultContinuity
    });
  }

  function confirmRelationshipMomentRemoval(eventId: string) {
    setConfirmation({
      title: "Remove this relationship moment?",
      detail: "Its current effect and any linked milestone will be removed.",
      actionLabel: "Remove moment",
      onConfirm: () => actions.removeRelationshipMoment(eventId)
    });
  }

  function confirmRelationshipReset(
    mode: "dimensions" | "restart",
    dimensions?: RelationshipMetric[]
  ) {
    const restart = mode === "restart";
    setConfirmation({
      title: restart ? "Restart this relationship?" : "Reset this interpretation?",
      detail: restart
        ? "Relationship history will restart, while every active boundary remains in force."
        : "The selected interpretation will reset while meaningful moments remain visible.",
      actionLabel: restart ? "Restart relationship" : "Reset interpretation",
      onConfirm: () => actions.resetRelationship(mode, dimensions)
    });
  }

  return (
    <main
      className="eidolon-room relative h-[100dvh] overflow-hidden text-[color:var(--color-text)]"
      data-companion-theme={companionTheme}
    >
      <div className="relative z-10 flex h-full min-h-0 flex-col">
        <DesktopMasthead
          active={view}
          characterName={characterName}
          inboxUnread={currentInboxUnread}
          theme={state.characterDraft.visual_theme}
          onNavigate={navigate}
          onOpenLibrary={() => setLibraryOpen(true)}
        />

        <CompanionHeader
          characterName={characterName}
          conversationTitle={
            view === "conversation"
              ? state.activeConversation?.title
              : view === "chronicle"
                ? `Chronicle · ${chronicleSections.find((item) => item.id === chronicleSection)?.label}`
                : "Settings"
          }
          privacyMode={state.activeConversationPrivacyMode}
          theme={state.characterDraft.visual_theme}
          relationshipLabel={relationshipLabel(state.relationship ? relationshipPhase(state.relationship) : "new connection")}
          unreadCount={state.conversations.reduce((total, conversation) => total + conversation.unread_count, 0)}
          onOpenLibrary={() => setLibraryOpen(true)}
        />

        <div className="min-h-0 flex-1 overflow-hidden pb-[var(--nav-height)] lg:pb-0">
          {view === "conversation" ? (
            <ChatSurface
              busy={interactionBusy}
              character={state.activeCharacter}
              characterScenario={characterScenarioPreset(state.activeCharacter)}
              contentMode={state.contentMode}
              conversationId={state.activeConversation?.id ?? null}
              continuityThreads={state.continuityThreads}
              draft={state.messageDraft}
              editableTitle={state.conversationTitle}
              editingMessageId={state.editingMessageId}
              error={experienceError}
              failedTurn={state.failedTurn}
              memoryCapturePolicy={characterMemoryCapturePolicy(state.activeCharacter)}
              messages={state.sortedMessages}
              loading={state.conversationSwitchingId === state.activeConversation?.id}
              unreadAfter={activeUnreadAfter}
              notice={state.notice}
              pendingOutgoingContent={state.pendingOutgoingContent}
              privateTurn={state.privateTurn}
              privacyMode={state.activeConversationPrivacyMode}
              rememberedMessageIds={rememberedMessageIds}
              rememberingMessageId={state.rememberingMessageId}
              scenarioDraft={state.conversationScenarioDraft}
              scenarioMode={conversationScenarioMode(state.activeConversation)}
              scenarioText={conversationCustomScenario(state.activeConversation)}
              sending={state.sending}
              setDraft={actions.setMessageDraft}
              setEditableTitle={actions.setConversationTitle}
              setPrivateTurn={actions.setPrivateTurn}
              setScenarioDraft={actions.setConversationScenarioDraft}
              streamPhase={state.streamPhase}
              streamingContent={state.streamingContent}
              threadActionId={state.threadActionId}
              threadDraft={state.threadDraft}
              setThreadDraft={actions.setThreadDraft}
              onAddContinuityThread={actions.addContinuityThread}
              onCancelEdit={actions.cancelEditMessage}
              onDelete={confirmMessageDeletion}
              onEdit={actions.startEditMessage}
              onOpenMemories={() => openChronicle("memories")}
              onDeleteContinuityThread={confirmThreadDeletion}
              onReopenContinuityThread={actions.reopenContinuityThread}
              onRemember={actions.rememberMessage}
              onResolveContinuityThread={actions.resolveContinuityThread}
              onReroll={actions.rerollMessage}
              onResetScenario={actions.resetActiveConversationScenario}
              onSaveScenario={actions.saveActiveConversationScenario}
              onSaveTitle={actions.saveConversationTitle}
              onSetPrivacyMode={actions.setActiveConversationPrivacyMode}
              onSubmit={actions.sendMessage}
              onRetryFailed={actions.retryFailedTurn}
              onStop={actions.stopResponse}
              onUnreadSeen={() => setUnreadEntry(null)}
            />
          ) : null}

          {view !== "conversation" ? (
            <div className="h-full overflow-y-auto overscroll-contain" ref={contentScrollRef}>
              {view === "chronicle" ? (
                <>
                  <ChronicleNavigation
                    active={chronicleSection}
                    inboxUnread={currentInboxUnread}
                    onNavigate={openChronicle}
                  />
                  {chronicleSection === "memories" ? (
                  <MemoryArchive
                    characterName={characterName}
                    editingMemoryId={state.editingMemoryId}
                    forgottenMemories={state.forgottenMemories}
                    forgottenMemoriesLoading={state.forgottenMemoriesLoading}
                    memories={state.memories}
                    memoryActionId={state.memoryActionId}
                    memoryContent={state.memoryContent}
                    memoryEditContent={state.memoryEditContent}
                    memoryImportance={state.memoryImportance}
                    memoryPinned={state.memoryPinned}
                    memoryType={state.memoryType}
                    memoryView={state.memoryView}
                    setEditingMemoryId={actions.setEditingMemoryId}
                    setMemoryContent={actions.setMemoryContent}
                    setMemoryEditContent={actions.setMemoryEditContent}
                    setMemoryImportance={actions.setMemoryImportance}
                    setMemoryPinned={actions.setMemoryPinned}
                    setMemoryType={actions.setMemoryType}
                    onAdd={actions.addMemory}
                    onChangeView={actions.changeMemoryView}
                    onClearCategory={actions.clearMemoryCategory}
                    onDelete={confirmMemoryDeletion}
                    onForget={actions.forgetMemories}
                    onForgetMemory={actions.forgetMemory}
                    onResolveConflict={actions.resolveMemoryConflict}
                    onRestoreMemory={actions.restoreMemory}
                    onSaveEdit={actions.saveMemoryEdit}
                    onTogglePinned={actions.toggleMemoryPinned}
                  />
                  ) : null}
                  {chronicleSection === "letters" ? (
                  <ProactiveInbox
                    characterId={state.activeCharacter?.id ?? null}
                    characterName={characterName}
                    key={state.activeCharacter?.id ?? "no-companion"}
                    token={state.token}
                    onReturnToChat={(item) => void returnToProactiveNote(item)}
                    onUnreadChange={updateInboxUnread}
                  />
                  ) : null}
                  {chronicleSection === "relationship" ? (
                  <RelationshipExperience
                    characterName={characterName}
                    draft={state.characterDraft}
                    journals={state.journals}
                    relationship={state.relationship}
                    relationshipActionId={state.relationshipActionId}
                    relationshipEvents={state.relationshipEvents}
                    timeline={state.timeline}
                    onCorrectRelationshipMoment={actions.correctRelationshipMoment}
                    onRemoveRelationshipMoment={confirmRelationshipMomentRemoval}
                    onResetRelationship={confirmRelationshipReset}
                  />
                  ) : null}
                  {chronicleSection === "moments" ? (
                  <MomentsJournal
                    characterName={characterName}
                    editSummary={state.journalEditSummary}
                    editTitle={state.journalEditTitle}
                    editingJournalId={state.editingJournalId}
                    journalActionId={state.journalActionId}
                    journals={state.journals}
                    setEditSummary={actions.setJournalEditSummary}
                    setEditTitle={actions.setJournalEditTitle}
                    setSummary={actions.setJournalSummary}
                    setTitle={actions.setJournalTitle}
                    summary={state.journalSummary}
                    title={state.journalTitle}
                    onAdd={actions.addJournal}
                    onCancelEdit={actions.cancelJournalEdit}
                    onDelete={confirmJournalDeletion}
                    onSaveEdit={actions.saveJournalEdit}
                    onStartEdit={actions.startJournalEdit}
                  />
                  ) : null}
                  {chronicleSection === "threads" ? (
                    <ThreadsChronicle
                      actionId={state.threadActionId}
                      characterName={characterName}
                      threads={state.continuityThreads}
                      onDelete={confirmThreadDeletion}
                      onReopen={actions.reopenContinuityThread}
                      onResolve={actions.resolveContinuityThread}
                      onReturn={(thread) => {
                        actions.setMessageDraft(`Can we come back to this: ${thread.content}`);
                        navigate("conversation");
                      }}
                    />
                  ) : null}
                </>
              ) : null}
              {view === "settings" ? (
                <SettingsExperience
                    accountActionId={state.accountActionId}
                    adultModeAvailable={state.adultModeAvailable}
                    adultReadinessState={state.adultReadinessState}
                    adultStatus={state.adultStatus}
                    characterName={characterName}
                    characterSaving={state.characterMutating}
                    contentMode={state.contentMode}
                    conversationCount={state.conversations.length}
                    deletingConversationId={state.deletingConversationId}
                    displayName={state.displayName}
                    draft={state.characterDraft}
                    memoryCount={state.memories.length}
                    messageCount={state.sortedMessages.length}
                    privacyMode={state.activeConversationPrivacyMode}
                    setDisplayName={actions.setDisplayName}
                    setDraft={actions.setCharacterDraft}
                    streaming={state.sending}
                    user={currentUser}
                    onChangeContentMode={(mode) => { actions.changeContentMode(mode); }}
                    onClearMemories={actions.clearMemories}
                    onClearAdultContinuity={confirmAdultContinuityDeletion}
                    onClearMessages={actions.clearConversationMessages}
                    onDeleteAccount={actions.deleteAccount}
                    onDeleteConversation={actions.deleteActiveConversation}
                    onExport={actions.exportAccount}
                    onLogout={() => { setView("conversation"); actions.clearAuth(); }}
                    onSaveCharacter={() => actions.saveCharacter()}
                    onSaveName={() => { void actions.updateUser({ display_name: state.displayName }); }}
                    onSetPrivacyMode={(mode) => { void actions.setActiveConversationPrivacyMode(mode); }}
                    onToggleAgeGate={() => { void actions.updateUser({ age_gate_confirmed: !currentUser.age_gate_confirmed }); }}
                />
              ) : null}
              <div className="fixed bottom-24 left-1/2 z-50 w-[min(92vw,34rem)] -translate-x-1/2 lg:bottom-6">
                <Feedback error={experienceError} notice={state.notice} />
              </div>
            </div>
          ) : null}
        </div>

        <MobileNavigation active={view} inboxUnread={currentInboxUnread} onNavigate={navigate} />
      </div>

      <ConversationLibrary
        activeCharacter={state.activeCharacter}
        activeConversation={state.activeConversation}
        busy={interactionBusy || librarySelectionBusy}
        characters={state.characters}
        conversations={state.conversations}
        creating={state.conversationCreating}
        open={libraryOpen}
        searchError={state.searchError}
        searchQuery={state.searchQuery}
        searchResults={state.searchResults}
        searchStatus={state.searchStatus}
        setSearchQuery={actions.setSearchQuery}
        onClose={closeLibrary}
        onCreateCompanion={() => setCreatingCompanion(true)}
        onCreateConversation={() => void createConversation()}
        onSearch={actions.searchMessages}
        onSelectCharacter={(character) => void openCharacter(character)}
        onSelectConversation={(conversation) => void openConversation(conversation)}
        onSelectSearchResult={openSearchResult}
      />

      {onboardingKey && state.activeCharacter ? (
        <OnboardingExperience
          initialDraft={state.characterDraft}
          storageKey={`eidolon:onboarding-draft:${currentUser.id}:${state.activeCharacter.id}`}
          userName={currentUser.display_name ?? "you"}
          onComplete={completeOnboarding}
        />
      ) : null}

      {creatingCompanion ? (
        <OnboardingExperience
          creatingAnother
          initialDraft={authoredCharacterDraft()}
          storageKey={`eidolon:onboarding-draft:${currentUser.id}:new`}
          userName={currentUser.display_name ?? "you"}
          onClose={() => setCreatingCompanion(false)}
          onComplete={completeNewCompanion}
        />
      ) : null}

      <ConfirmationDialog request={confirmation} onClose={() => setConfirmation(null)} />
    </main>
  );
}

function CompanionHeader({ characterName, conversationTitle, privacyMode, theme, relationshipLabel, unreadCount, onOpenLibrary }: { characterName: string; conversationTitle: string | null | undefined; privacyMode: ConversationPrivacyMode; theme: string; relationshipLabel: string; unreadCount: number; onOpenLibrary: () => void }) {
  return (
    <header className="safe-area-header relative z-40 flex min-h-[var(--header-height)] items-center justify-between gap-4 border-b border-[color:var(--color-border)] bg-[color:var(--color-canvas)] px-4 sm:px-6 lg:px-8">
      <button aria-label={`Open companions and conversations with ${characterName}`} className="group flex min-h-11 min-w-0 items-center gap-3 rounded-[var(--radius-md)] pr-3 text-left transition hover:bg-[color:var(--color-surface-quiet)]" onClick={onOpenLibrary} type="button">
        <CompanionPortrait decorative name={characterName} size="small" theme={theme} />
        <span className="min-w-0">
          <span className="flex items-center gap-2">
            <span className="truncate font-eidolon-display text-xl text-[color:var(--color-text)]">{characterName}</span>
            <Icon className="h-3.5 w-3.5 text-[color:var(--color-text-faint)] transition group-hover:text-[color:var(--color-accent-soft)]" name="chevron-down" />
          </span>
          <span className="block max-w-[55vw] truncate text-[0.7rem] text-[color:var(--color-text-muted)] sm:max-w-sm">
            {conversationTitle?.trim() || relationshipLabel}
            {privacyMode === "private" ? " · Private" : ""}
          </span>
        </span>
      </button>
      <button className="relative flex min-h-11 items-center gap-2 rounded-[var(--radius-md)] border border-[color:var(--color-border)] px-3 text-xs text-[color:var(--color-text-muted)] transition hover:border-[color:var(--color-border-strong)] hover:text-[color:var(--color-text)]" onClick={onOpenLibrary} type="button">
        <Icon className="h-4 w-4" name="archive" />
        <span className="hidden sm:inline">Conversations</span>
        {unreadCount > 0 ? (
          <span className="grid h-4 min-w-4 place-items-center rounded-full bg-[color:var(--color-accent)] px-1 text-[0.58rem] font-semibold text-[color:var(--color-accent-ink)]">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        ) : null}
      </button>
    </header>
  );
}

function DesktopMasthead({ active, characterName, theme, inboxUnread, onNavigate, onOpenLibrary }: { active: AppView; characterName: string; theme: string; inboxUnread: number; onNavigate: (view: AppView) => void; onOpenLibrary: () => void }) {
  return (
    <header className="hidden min-h-[3.75rem] shrink-0 items-center border-b border-[color:var(--color-border)] bg-[color:var(--color-canvas-deep)] px-8 lg:flex">
      <div className="mx-auto flex w-full max-w-[var(--measure-wide)] items-center justify-between gap-8">
        <EidolonWordmark compact />
        <nav aria-label="Primary" className="flex items-stretch self-stretch">
          {destinations.map((item) => (
            <NavigationButton
              active={active === item.id}
              badge={item.id === "chronicle" ? inboxUnread : 0}
              icon={item.icon}
              key={item.id}
              label={item.label}
              onClick={() => onNavigate(item.id)}
            />
          ))}
        </nav>
        <button className="flex min-h-11 min-w-0 items-center gap-2 rounded-[var(--radius-md)] px-2 text-left transition hover:bg-[color:var(--color-surface-quiet)]" onClick={onOpenLibrary} type="button">
          <CompanionPortrait decorative name={characterName} quiet size="small" theme={theme} />
          <span className="max-w-36 truncate text-xs text-[color:var(--color-text-soft)]">{characterName}</span>
          <Icon className="h-3.5 w-3.5 text-[color:var(--color-text-faint)]" name="chevron-down" />
        </button>
      </div>
    </header>
  );
}

function NavigationButton({ active, badge, icon, label, onClick }: { active: boolean; badge: number; icon: IconName; label: string; onClick: () => void }) {
  return (
    <button
      aria-current={active ? "page" : undefined}
      aria-label={badge > 0 ? `${label}, ${badge} unread letters` : label}
      className={`relative flex min-h-11 items-center gap-2 border-b px-5 text-xs transition ${
        active
          ? "border-[color:var(--color-accent)] text-[color:var(--color-text)]"
          : "border-transparent text-[color:var(--color-text-muted)] hover:text-[color:var(--color-text)]"
      }`}
      onClick={onClick}
      type="button"
    >
      <Icon className="h-4 w-4" name={icon} />
      <span>{label}</span>
      {badge > 0 ? (
        <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[color:var(--color-accent)]" />
      ) : null}
    </button>
  );
}

function ChronicleNavigation({ active, inboxUnread, onNavigate }: { active: ChronicleSection; inboxUnread: number; onNavigate: (section: ChronicleSection) => void }) {
  return (
    <div className="sticky top-0 z-30 border-b border-[color:var(--color-border)] bg-[color:var(--color-canvas)] px-4 sm:px-8">
      <nav aria-label="Chronicle sections" className="hide-scrollbar mx-auto flex max-w-[var(--measure-wide)] gap-1 overflow-x-auto">
        {chronicleSections.map((section) => {
          const unread = section.id === "letters" ? inboxUnread : 0;
          return (
            <button
              aria-current={active === section.id ? "page" : undefined}
              aria-label={unread > 0 ? `${section.label}, ${unread} unread` : section.label}
              className={`relative flex min-h-12 shrink-0 items-center gap-2 border-b px-3 text-xs transition ${
                active === section.id
                  ? "border-[color:var(--color-accent)] text-[color:var(--color-text)]"
                  : "border-transparent text-[color:var(--color-text-muted)] hover:text-[color:var(--color-text)]"
              }`}
              key={section.id}
              onClick={() => onNavigate(section.id)}
              type="button"
            >
              <Icon className="h-4 w-4" name={section.icon} />
              {section.label}
              {unread > 0 ? (
                <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[color:var(--color-accent)]" />
              ) : null}
            </button>
          );
        })}
      </nav>
    </div>
  );
}

function ThreadsChronicle({ characterName, threads, ...actions }: { characterName: string; threads: ContinuityThread[]; actionId: string | null; onDelete: (thread: ContinuityThread) => void; onReopen: (thread: ContinuityThread) => void; onResolve: (thread: ContinuityThread) => void; onReturn: (thread: ContinuityThread) => void }) {
  return (
    <div className="mx-auto w-full max-w-6xl px-5 pb-28 pt-8 sm:px-8 sm:pt-12 lg:px-12">
      <PageHeading
        description={`Plans, promises, rituals, repairs, and follow-ups you explicitly asked ${characterName} to carry forward.`}
        eyebrow="Unfinished strands"
        title="Threads"
      />
      <LivingThreadsStory characterName={characterName} threads={threads} {...actions} />
    </div>
  );
}

function MobileNavigation({ active, inboxUnread, onNavigate }: { active: AppView; inboxUnread: number; onNavigate: (view: AppView) => void }) {
  return (
    <nav aria-label="Primary" className="safe-area-nav fixed inset-x-0 bottom-0 z-50 grid min-h-[var(--nav-height)] grid-cols-3 border-t border-[color:var(--color-border)] bg-[color:var(--color-canvas-deep)] px-2 lg:hidden">
      {destinations.map((item) => {
        const unread = item.id === "chronicle" ? inboxUnread : 0;
        return (
          <button
            aria-current={active === item.id ? "page" : undefined}
            aria-label={unread > 0 ? `${item.label}, ${unread} unread letters` : item.label}
            className={`relative flex min-h-14 min-w-0 flex-col items-center justify-center gap-1 text-[0.68rem] transition ${
              active === item.id
                ? "text-[color:var(--color-text)]"
                : "text-[color:var(--color-text-muted)]"
            }`}
            key={item.id}
            onClick={() => onNavigate(item.id)}
            type="button"
          >
            <Icon className="h-[1.05rem] w-[1.05rem]" name={item.icon} />
            {unread > 0 ? (
              <span aria-hidden="true" className="absolute right-[30%] top-2 h-1.5 w-1.5 rounded-full bg-[color:var(--color-accent)]" />
            ) : null}
            <span className="truncate">{item.label}</span>
            {active === item.id ? (
              <span className="absolute top-0 h-px w-10 bg-[color:var(--color-accent)]" />
            ) : null}
          </button>
        );
      })}
    </nav>
  );
}

function SessionOpening() {
  return <main className="eidolon-room relative flex min-h-[100svh] items-center justify-center overflow-hidden px-6 text-[color:var(--color-text)]"><div aria-live="polite" className="relative z-10 text-center" role="status"><EidolonWordmark /><p className="mt-6 text-xs tracking-wide text-[color:var(--color-text-muted)]">Opening your private space</p><span className="mx-auto mt-5 block h-px w-24 overflow-hidden bg-[color:var(--color-border)]"><span className="block h-full w-1/2 animate-pulse bg-[color:var(--color-accent)]" /></span></div></main>;
}

function relationshipLabel(phase: string): string {
  const labels: Record<string, string> = { "new connection": "You’ve only just met", "warming up": "You’re finding a rhythm", "trusted warmth": "Trust is taking root", "close bond": "A deeply familiar presence", "repair arc": "A little tenderness is needed" };
  return labels[phase] ?? "Here with you";
}

function scrollViewKey(view: AppView, chronicleSection: ChronicleSection): ScrollView {
  return view === "chronicle" ? `chronicle:${chronicleSection}` : view;
}
