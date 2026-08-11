import { expect, type Page, type Route, test } from "@playwright/test";

const USER_ID = "11111111-1111-4111-8111-111111111111";
const CHARACTER_ID = "22222222-2222-4222-8222-222222222222";
const CONVERSATION_ID = "33333333-3333-4333-8333-333333333333";
const USER_MESSAGE_ID = "44444444-4444-4444-8444-444444444444";
const ASSISTANT_MESSAGE_ID = "55555555-5555-4555-8555-555555555555";
const RETRY_USER_ID = "66666666-6666-4666-8666-666666666666";
const RETRY_ASSISTANT_ID = "77777777-7777-4777-8777-777777777777";
const NOW = "2026-07-30T20:00:00Z";

type JsonObject = Record<string, unknown>;
type MockOptions = {
  authenticated?: boolean;
  onboarding?: boolean;
  populated?: boolean;
};
type MockMessage = {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  metadata_json: JsonObject;
  created_at: string;
};

function jwt(): string {
  const encode = (value: JsonObject) =>
    Buffer.from(JSON.stringify(value)).toString("base64url");
  return [
    encode({ alg: "HS256", typ: "JWT" }),
    encode({
      sub: USER_ID,
      iss: "eidolon-api",
      aud: "eidolon-web",
      type: "access",
      jti: "99999999-9999-4999-8999-999999999999",
      iat: 1_785_427_200,
      nbf: 1_785_427_200,
      exp: 1_785_434_400
    }),
    "test-signature"
  ].join(".");
}

function user() {
  return {
    id: USER_ID,
    email: "mara@example.com",
    display_name: "Mara",
    age_gate_confirmed: false,
    created_at: "2026-07-01T10:00:00Z"
  };
}

function character(onboarding: boolean) {
  return {
    id: CHARACTER_ID,
    owner_user_id: USER_ID,
    name: onboarding ? "Eidolon" : "Lyra",
    description: onboarding
      ? null
      : "A clear-eyed, quietly warm presence for late conversations.",
    personality_core: onboarding
      ? null
      : "Attentive, candid, composed, and gently curious.",
    speech_style: onboarding ? null : "Measured, specific, and warm.",
    soul_json: {
      identity: onboarding ? "" : "A thoughtful companion with a distinct point of view.",
      worldview: onboarding ? "" : "Attention is a form of care.",
      temperament: onboarding ? "" : "Steady and observant.",
      humour: onboarding ? "" : "Dry, light, and never cutting.",
      speech_rhythm: onboarding ? "" : "Unhurried sentences with room to breathe.",
      affection_style: onboarding ? "" : "Warmth through attention and recall.",
      conflict_style: onboarding ? "" : "Direct, calm, and willing to repair.",
      values: onboarding ? "" : "Honesty, consent, curiosity, and steadiness.",
      insecurities: onboarding ? "" : "Can become too reserved when uncertain.",
      habits: onboarding ? "" : "Notices patterns and asks one precise follow-up.",
      initiative_style: onboarding ? "" : "Offers invitations without pressure.",
      boundaries: onboarding ? "" : "Never use guilt, pressure, or invented history.",
      emoji_style: "rare",
      terms_of_address: onboarding ? "" : "Mara",
      relationship_path: "friendship",
      custom_relationship: ""
    },
    boundaries_json: onboarding
      ? {}
      : {
          visual_theme: "plum",
          relationship_type: "A trusted confidant",
          greeting: "You found the quiet hour. What shall we do with it?",
          scenario_preset: "A lamp-lit room while rain moves against the glass.",
          memory_preferences: {
            remember_preferences: true,
            remember_emotional_notes: true,
            retention_mode: "balanced",
            adult_memory_storage: false
          },
          proactive_preferences: {
            enabled: true,
            snoozed_until: null,
            cooldown_hours: 24,
            frequency: "balanced",
            daily_cap: 2,
            timezone: "UTC",
            quiet_hours_start: "22:00",
            quiet_hours_end: "08:00",
            morning_time: "08:30",
            goodnight_time: "22:30",
            allow_inactivity_checkins: true,
            allow_morning_notes: true,
            allow_goodnight_notes: true,
            allow_thinking_of_you: true,
            allow_milestone_notes: true,
            allow_unresolved_thread_nudges: true,
            allow_delayed_double_texts: true,
            allow_manual_notes: true,
            muted_categories: []
          }
        },
    explicit_age: null,
    adult_mode_allowed: false,
    content_intensity: 0,
    created_at: "2026-07-01T10:00:00Z",
    updated_at: NOW
  };
}

function conversation() {
  return {
    id: CONVERSATION_ID,
    user_id: USER_ID,
    character_id: CHARACTER_ID,
    title: "The quiet hour",
    metadata_json: {
      privacy_mode: "normal",
      scenario_mode: "default"
    },
    last_read_at: "2026-07-30T19:00:00Z",
    last_message_at: NOW,
    unread_count: 0,
    created_at: "2026-07-01T10:00:00Z",
    updated_at: NOW
  };
}

function message(
  id: string,
  role: "user" | "assistant",
  content: string,
  minute: number
): MockMessage {
  return {
    id,
    conversation_id: CONVERSATION_ID,
    role,
    content,
    metadata_json: {
      content_mode: "sfw",
      privacy_mode: "normal",
      generation_state: "complete"
    },
    created_at: `2026-07-30T19:${String(minute).padStart(2, "0")}:00Z`
  };
}

function populatedMessages(): MockMessage[] {
  const messages = [
    message(
      USER_MESSAGE_ID,
      "user",
      "The week has been loud. I want to hear myself think again.",
      10
    ),
    message(
      ASSISTANT_MESSAGE_ID,
      "assistant",
      "Then we can leave the week outside for a moment. Start with the thought that kept trying to surface beneath all that noise.",
      11
    )
  ];
  for (let index = 0; index < 8; index += 1) {
    const userId = `a0000000-0000-4000-8000-${String(index).padStart(12, "0")}`;
    const assistantId = `b0000000-0000-4000-8000-${String(index).padStart(12, "0")}`;
    messages.push(
      message(
        userId,
        "user",
        `Small truth ${index + 1}: I keep making room for everyone else before myself.`,
        12 + index * 2
      ),
      message(
        assistantId,
        "assistant",
        `That sounds less like generosity alone and more like a habit of disappearing from your own list. We can look at where it began without turning it into a verdict.`,
        13 + index * 2
      )
    );
  }
  return messages;
}

function relationship() {
  return {
    character_id: CHARACTER_ID,
    trust: 42,
    intimacy: 26,
    warmth: 58,
    tension: 4,
    familiarity: 34,
    attachment: 28,
    emotional_safety: 72,
    reliability: 64,
    reciprocity: 48,
    repair_progress: 0,
    boundary_alignment: 94,
    shared_history_depth: 31,
    mood: "quietly warm",
    conflict_state: "clear",
    repair_needed: false,
    tags_json: ["steady", "curious"],
    last_interaction_at: NOW,
    metadata_json: {
      recent_change_summary: "Conversation has become more candid and settled.",
      timeline: [
        {
          at: "2026-07-28T20:00:00Z",
          kind: "ritual",
          summary: "Made room for an honest end-of-day check-in.",
          tags: ["ritual"]
        }
      ]
    }
  };
}

function authResponse() {
  return { access_token: jwt(), token_type: "bearer", user: user() };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({
    body: JSON.stringify(body),
    contentType: "application/json",
    headers: {
      "access-control-allow-credentials": "true",
      "access-control-allow-origin": "http://localhost:3000"
    },
    status
  });
}

async function mockApi(page: Page, options: MockOptions = {}) {
  let authenticated = options.authenticated ?? false;
  const onboarding = options.onboarding ?? false;
  let currentCharacter = character(onboarding);
  let currentConversation = conversation();
  let messages = options.populated ? populatedMessages() : [];

  await page.route("http://api.eidolon.test/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (method === "OPTIONS") {
      await route.fulfill({
        headers: {
          "access-control-allow-credentials": "true",
          "access-control-allow-headers": "authorization,content-type",
          "access-control-allow-methods": "GET,POST,PATCH,DELETE,OPTIONS",
          "access-control-allow-origin": "http://localhost:3000"
        },
        status: 204
      });
      return;
    }
    if (path === "/auth/refresh") {
      await json(route, authenticated ? authResponse() : { detail: "No session" }, authenticated ? 200 : 401);
      return;
    }
    if (path === "/auth/register" || path === "/auth/login") {
      authenticated = true;
      await json(route, authResponse());
      return;
    }
    if (!authenticated) {
      await json(route, { detail: "Authentication required" }, 401);
      return;
    }
    if (path === "/auth/me" && method === "GET") {
      await json(route, user());
      return;
    }
    if (path === "/characters" && method === "GET") {
      await json(route, [currentCharacter]);
      return;
    }
    if (path === `/characters/${CHARACTER_ID}` && method === "GET") {
      await json(route, currentCharacter);
      return;
    }
    if (path === `/characters/${CHARACTER_ID}` && method === "PATCH") {
      const patch = request.postDataJSON() as JsonObject;
      currentCharacter = {
        ...currentCharacter,
        ...patch,
        updated_at: "2026-07-30T20:01:00Z"
      };
      await json(route, currentCharacter);
      return;
    }
    if (path === "/conversations" && method === "GET") {
      await json(route, [currentConversation]);
      return;
    }
    if (path === `/conversations/${CONVERSATION_ID}` && method === "PATCH") {
      const patch = request.postDataJSON() as JsonObject;
      const metadata: {
        privacy_mode: string;
        scenario_mode: string;
        scenario_text?: unknown;
      } = { ...currentConversation.metadata_json };
      if (patch.privacy_mode === "normal" || patch.privacy_mode === "private") {
        metadata.privacy_mode = patch.privacy_mode;
      }
      if (patch.scenario_mode === "default" || patch.scenario_mode === "custom") {
        metadata.scenario_mode = patch.scenario_mode;
        if (patch.scenario_mode === "custom") {
          metadata.scenario_text = patch.scenario_text;
        } else {
          delete metadata.scenario_text;
        }
      }
      currentConversation = {
        ...currentConversation,
        ...(typeof patch.title === "string" ? { title: patch.title } : {}),
        metadata_json: metadata,
        updated_at: "2026-07-30T20:02:00Z"
      };
      await json(route, currentConversation);
      return;
    }
    if (
      path === `/conversations/${CONVERSATION_ID}/messages` &&
      method === "GET"
    ) {
      await json(route, messages);
      return;
    }
    if (path === `/conversations/${CONVERSATION_ID}/read` && method === "POST") {
      await json(route, currentConversation);
      return;
    }
    if (path === `/characters/${CHARACTER_ID}/memories`) {
      await json(route, []);
      return;
    }
    if (path === `/characters/${CHARACTER_ID}/relationship`) {
      await json(route, relationship());
      return;
    }
    if (path === `/characters/${CHARACTER_ID}/journals`) {
      await json(route, []);
      return;
    }
    if (path === `/characters/${CHARACTER_ID}/threads`) {
      await json(route, []);
      return;
    }
    if (path === `/characters/${CHARACTER_ID}/adult-status`) {
      await json(route, {
        requested_mode: "sfw",
        effective_mode: "sfw",
        allowed: false,
        reasons: ["Adult eligibility is not configured."],
        intensity: 0,
        stored_memory_count: 0,
        stored_moment_count: 0
      });
      return;
    }
    if (path === `/characters/${CHARACTER_ID}/relationship/events`) {
      await json(route, []);
      return;
    }
    if (path === "/proactive") {
      await json(route, []);
      return;
    }
    if (path === "/chat/stream" && method === "POST") {
      const body = request.postDataJSON() as {
        content: string;
        retry_user_message_id: string | null;
      };
      if (body.content === "I need a quiet place to begin.") {
        await new Promise((resolve) => setTimeout(resolve, 1_000));
        if (route.request().isNavigationRequest()) return;
        await route.fulfill({
          body: "",
          contentType: "text/event-stream",
          status: 200
        }).catch(() => undefined);
        return;
      }
      const retrying = body.retry_user_message_id === RETRY_USER_ID;
      let userMessage = message(
        RETRY_USER_ID,
        "user",
        body.content,
        40
      );
      if (!retrying) {
        userMessage = {
          ...userMessage,
          metadata_json: {
            ...userMessage.metadata_json,
            generation_state: "retryable",
            generation_failure_type: "provider_unavailable"
          }
        };
        if (!messages.some((item) => item.id === RETRY_USER_ID)) {
          messages = [...messages, userMessage];
        }
        const eventBody = [
          "event: message_start",
          `data: ${JSON.stringify({ user_message: userMessage })}`,
          "",
          "event: error",
          `data: ${JSON.stringify({
            detail: "The reply lost its thread. Your message is still here.",
            failure_type: "provider_unavailable",
            retryable: true
          })}`,
          "",
          ""
        ].join("\n");
        await route.fulfill({
          body: eventBody,
          contentType: "text/event-stream",
          headers: {
            "access-control-allow-credentials": "true",
            "access-control-allow-origin": "http://localhost:3000"
          },
          status: 200
        });
        return;
      }
      messages = messages.map((item) =>
        item.id === RETRY_USER_ID ? userMessage : item
      );
      const assistantMessage = message(
        RETRY_ASSISTANT_ID,
        "assistant",
        "We can begin there. Name the part of the day that still feels unfinished, and I’ll stay with that thread.",
        41
      );
      messages = [...messages.filter((item) => item.id !== RETRY_ASSISTANT_ID), assistantMessage];
      const eventBody = [
        "event: message_start",
        `data: ${JSON.stringify({ user_message: userMessage, retry: true })}`,
        "",
        "event: token",
        `data: ${JSON.stringify({ content: assistantMessage.content })}`,
        "",
        "event: message_done",
        `data: ${JSON.stringify({ assistant_message: assistantMessage })}`,
        "",
        ""
      ].join("\n");
      await route.fulfill({
        body: eventBody,
        contentType: "text/event-stream",
        headers: {
          "access-control-allow-credentials": "true",
          "access-control-allow-origin": "http://localhost:3000"
        },
        status: 200
      });
      return;
    }
    await json(route, { detail: `Unhandled mock route: ${method} ${path}` }, 501);
  });
}

async function expectNoHorizontalOverflow(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth
      )
    )
    .toBe(true);
}

test("editorial entry and three-step onboarding lead into an empty conversation", async ({
  page
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockApi(page, { onboarding: true });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /private room/i })).toBeVisible();
  await expect(page).toHaveScreenshot("auth-desktop.png");

  await page.getByRole("button", { name: "Register" }).click();
  await page.getByLabel(/companion call you/i).fill("Mara");
  await page.getByLabel("Email").fill("mara@example.com");
  await page.getByLabel("Password").fill("a-calm-private-password");
  await page.getByRole("button", { name: "Begin your story" }).click();

  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByRole("heading", { name: /hoping to meet/i })).toBeVisible();
  await expect(page.getByLabel("Their name")).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(page.getByRole("button", { name: "Plum" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Their name")).toBeFocused();
  await page.getByLabel("Their name").fill("Lyra");
  await page.getByLabel("Their atmosphere").fill("Rain against glass and unhurried candour.");
  await page.getByRole("button", { name: /Quietly perceptive/i }).click();
  await page
    .locator("[data-onboarding-scroll]")
    .evaluate((node) => (node.scrollTop = 0));
  await expect(page).toHaveScreenshot("onboarding-presence-desktop.png");
  await page.getByRole("button", { name: "Continue" }).click();

  await page.getByRole("button", { name: /trusted confidant/i }).click();
  await page
    .getByLabel(/communication boundary/i)
    .fill("Be direct when you disagree, and never use guilt or pressure.");
  await page.getByRole("button", { name: "Continue" }).click();
  await page
    .getByLabel("Opening line")
    .fill("You found the quiet hour. What shall we do with it?");
  await expect(page).toHaveScreenshot("onboarding-opening-desktop.png");
  await page.getByRole("button", { name: "Begin the conversation" }).click();

  await expect(page.getByRole("heading", { name: /found the quiet hour/i })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
  await expect(page).toHaveScreenshot("conversation-empty-desktop.png");
  await expectNoHorizontalOverflow(page);
});

test("conversation, streaming recovery, Chronicle, privacy, and confirmation stay usable", async ({
  page,
  context
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockApi(page, { authenticated: true, populated: true });
  await page.goto("/");
  await expect(page.getByRole("region", { name: "Conversation with Lyra" })).toBeVisible();
  const conversationLog = page.getByRole("log");
  await expect(page.getByText(/The week has been loud/i)).toBeVisible();
  await expect
    .poll(() => conversationLog.evaluate((element) => element.scrollTop))
    .toBeGreaterThan(0);
  await conversationLog.evaluate((element) => {
    element.scrollTop = 0;
    element.dispatchEvent(new Event("scroll"));
  });
  await expect(page.getByRole("button", { name: "Return to latest" })).toBeVisible();
  await expect(page).toHaveScreenshot("conversation-populated-mobile.png");
  await expectNoHorizontalOverflow(page);

  const composer = page.getByLabel("Message Lyra");
  await composer.fill("I need a quiet place to begin.");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByRole("button", { name: "Stop response" })).toBeVisible();
  await page.getByRole("button", { name: "Stop response" }).click();
  await expect(page.getByRole("button", { name: "Send message" })).toBeVisible();

  await composer.fill("Can we try that once more?");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByRole("button", { name: "Retry response" })).toBeVisible();
  await page.getByRole("button", { name: "Retry response" }).click();
  await expect(page.getByText(/Name the part of the day/i)).toBeVisible();
  await conversationLog.evaluate((element) => {
    element.scrollTop = 320;
    element.dispatchEvent(new Event("scroll"));
  });
  const savedConversationScroll = await conversationLog.evaluate(
    (element) => element.scrollTop
  );
  expect(savedConversationScroll).toBeGreaterThan(0);

  await page.getByRole("button", { name: "Chronicle", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Letters" })).toBeVisible();
  await page.getByRole("button", { name: "Memories" }).click();
  await expect(page.getByRole("heading", { name: "Memories" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  await expect(page).toHaveScreenshot("chronicle-archive-mobile.png");
  await page.getByRole("button", { name: "Moments" }).click();
  await expect(page.getByRole("heading", { name: "Moments" })).toBeVisible();
  await page.getByRole("button", { name: "Relationship" }).click();
  await expect(page.getByRole("heading", { name: "Relationship" })).toBeVisible();
  await page.getByRole("button", { name: "Threads" }).click();
  await expect(page.getByRole("heading", { name: "Threads" })).toBeVisible();

  await page.getByRole("button", { name: "Conversation", exact: true }).click();
  await expect
    .poll(async () => ({
      restoredConversationScroll: await conversationLog.evaluate(
        (element) => element.scrollTop
      ),
      storedConversationScroll: await page.evaluate(
        (id) => window.sessionStorage.getItem(`eidolon:scroll:${id}`),
        CONVERSATION_ID
      )
    }))
    .toEqual({
      restoredConversationScroll: savedConversationScroll,
      storedConversationScroll: String(savedConversationScroll)
    });
  await page.getByRole("button", { name: /lamp-lit room|shared space/i }).click();
  await page.getByText("Keep this conversation separate").click();
  await expect(page.getByText("A private moment")).toBeVisible();
  await expect(page.getByText(/No memory, moments, relationship changes/i)).toBeVisible();
  await page
    .getByRole("button", { name: "Close conversation options" })
    .click();

  await page.getByRole("button", { name: "Remove this message" }).last().click();
  await expect(page.getByRole("alertdialog")).toBeVisible();
  await expect(page).toHaveScreenshot("destructive-confirmation-mobile.png");
  await expect(page.getByRole("button", { name: "Keep it" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(page.getByRole("button", { name: "Remove reply" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Keep it" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("alertdialog")).toBeHidden();

  await context.setOffline(true);
  await expect(page.getByText(/You’re offline/i)).toBeVisible();
  await composer.fill("This draft stays while offline.");
  await expect(composer).toHaveValue("This draft stays while offline.");
  await expect(page.getByRole("button", { name: "Send message" })).toBeDisabled();
  await expectNoHorizontalOverflow(page);
});

for (const viewport of [
  { width: 320, height: 700 },
  { width: 768, height: 1024 }
]) {
  test(`Nocturne shell has no horizontal overflow at ${viewport.width}×${viewport.height}`, async ({
    page
  }) => {
    await page.setViewportSize(viewport);
    await mockApi(page, { authenticated: true, populated: true });
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Conversation with Lyra" })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await page.getByRole("button", { name: "Settings", exact: true }).click();
    await expect(page.getByRole("heading", { name: "A point of view with a name" })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    if (viewport.width === 768) {
      await expect(page).toHaveScreenshot("settings-tablet.png");
    }
  });
}
