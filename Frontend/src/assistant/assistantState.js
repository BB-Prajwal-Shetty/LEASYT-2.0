export const WELCOME_PROMPTS = [
  'Show books under ₹50/day',
  'Recommend camera gear',
  'How do returns work?',
];

export function createConversationId() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `leasy-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function createMessageId() {
  return typeof crypto !== 'undefined' && crypto.randomUUID
    ? crypto.randomUUID()
    : `message-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function createWelcomeMessage() {
  return {
    id: 'welcome',
    role: 'assistant',
    content:
      'I can help you search active LEASYT rentals, compare products, read confirmed policies, and check your order, payment, refund, and request status when signed in. Displayed availability is informational and does not reserve items.',
    createdAt: new Date().toISOString(),
    isWelcome: true,
    products: [],
    sources: [],
    suggestedPrompts: WELCOME_PROMPTS,
  };
}

export function createInitialMessages() {
  return [createWelcomeMessage()];
}

export function waitForPacingDelay(remainingMs, signal) {
  if (remainingMs <= 0 || signal?.aborted) {
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    const onAbort = () => {
      clearTimeout(timerId);
      resolve();
    };
    const timerId = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, remainingMs);
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

/**
 * Pure coordinator for Jinjurli conversation state, auth transitions,
 * pending auth-loading submissions, duplicate guards, and stale-response cancellation.
 */
export function createAssistantCoordinator({
  sendTurn,
  onLogout,
  onStateChange,
  pacingDelayMs = 220,
}) {
  let state = {
    messages: createInitialMessages(),
    conversationId: createConversationId(),
    isResponding: false,
  };
  let requestSequence = 0;
  let isResponding = false;
  let abortController = null;
  let authLoading = true;
  let pendingTurn = null;
  let previousUserId = null;
  let unauthorizedResetRequestId = null;
  let logoutHandler = onLogout;
  let stateListener = onStateChange;

  function emitState(nextPartial) {
    state = { ...state, ...nextPartial };
    stateListener?.(state);
  }

  function resetConversationState() {
    requestSequence += 1;
    abortController?.abort();
    abortController = null;
    pendingTurn = null;
    unauthorizedResetRequestId = null;
    isResponding = false;
    emitState({
      messages: createInitialMessages(),
      conversationId: createConversationId(),
      isResponding: false,
    });
  }

  async function executeTurn({
    content: cleanContent,
    context,
    appendUserMessage,
    excludedHistoryMessageId = null,
  }) {
    const requestId = ++requestSequence;
    isResponding = true;

    abortController?.abort();
    const controller = new AbortController();
    abortController = controller;

    const currentMessages = state.messages;
    const userMessage = appendUserMessage
      ? {
          id: createMessageId(),
          role: 'user',
          content: cleanContent,
          createdAt: new Date().toISOString(),
        }
      : null;
    const baseMessages = appendUserMessage
      ? [...currentMessages, userMessage]
      : currentMessages.filter((message) => !message.isError);
    const requestHistory = baseMessages.filter(
      (message) =>
        message.id !== userMessage?.id &&
        message.id !== excludedHistoryMessageId &&
        !message.isWelcome &&
        !message.isError &&
        !message.requiresAuth
    );

    emitState({
      messages: baseMessages,
      isResponding: true,
    });

    const handleTurnUnauthorized = () => {
      unauthorizedResetRequestId = requestId;
      logoutHandler?.();
    };

    try {
      const startedAt = Date.now();
      const response = await sendTurn(
        {
          conversationId: state.conversationId,
          message: cleanContent,
          history: requestHistory.map(({ role, content: messageContent }) => ({
            role,
            content: messageContent,
          })),
          context,
        },
        {
          signal: controller.signal,
          onUnauthorized: handleTurnUnauthorized,
        }
      );

      await waitForPacingDelay(
        Math.max(0, pacingDelayMs - (Date.now() - startedAt)),
        controller.signal
      );

      if (controller.signal.aborted || requestId !== requestSequence) {
        return;
      }

      const nextConversationId = response.conversationId || state.conversationId;
      const assistantMessage = {
        id: createMessageId(),
        role: 'assistant',
        content: response.message,
        createdAt: new Date().toISOString(),
        products: response.products || [],
        customerData: response.customerData || null,
        sources: response.sources || [],
        suggestedPrompts: response.suggestedPrompts || [],
        intent: response.intent,
        status: response.status,
        grounded: Boolean(response.grounded),
        requiresAuth: Boolean(response.requiresAuth),
      };

      const triggeredSessionClear = unauthorizedResetRequestId === requestId;
      if (triggeredSessionClear) {
        unauthorizedResetRequestId = null;
        emitState({
          conversationId: createConversationId(),
          messages: [
            createWelcomeMessage(),
            ...(userMessage ? [userMessage] : []),
            assistantMessage,
          ],
        });
        return;
      }

      emitState({
        conversationId: nextConversationId,
        messages: [...baseMessages, assistantMessage],
      });
    } catch (err) {
      if (unauthorizedResetRequestId === requestId) {
        unauthorizedResetRequestId = null;
        resetConversationState();
        return;
      }
      if (
        controller.signal.aborted ||
        err?.name === 'AbortError' ||
        requestId !== requestSequence
      ) {
        return;
      }

      const errorContent =
        err instanceof Error && err.message
          ? err.message
          : 'I couldn’t get a reply from the assistant service. No cart or booking changes were made. Please retry, or ask a different question.';

      emitState({
        messages: [
          ...baseMessages,
          {
            id: createMessageId(),
            role: 'assistant',
            content: errorContent,
            createdAt: new Date().toISOString(),
            products: [],
            sources: [],
            suggestedPrompts: [],
            isError: true,
          },
        ],
      });
    } finally {
      if (abortController === controller) {
        abortController = null;
      }
      if (requestId === requestSequence) {
        isResponding = false;
        emitState({ isResponding: false });
      }
    }
  }

  function runTurn(content, context, appendUserMessage, excludedHistoryMessageId = null) {
    const cleanContent = typeof content === 'string' ? content.trim() : '';
    if (!cleanContent || isResponding) {
      return false;
    }

    const turn = {
      content: cleanContent,
      context,
      appendUserMessage,
      excludedHistoryMessageId,
    };

    if (authLoading) {
      pendingTurn = turn;
      isResponding = true;
      emitState({ isResponding: true });
      return true;
    }

    void executeTurn(turn);
    return true;
  }

  return {
    getState: () => state,
    setCallbacks: ({ onLogout: nextLogout, onStateChange: nextListener }) => {
      logoutHandler = nextLogout;
      stateListener = nextListener;
    },
    handleAuthChange: ({ authLoading: nextAuthLoading, userId }) => {
      authLoading = Boolean(nextAuthLoading);
      if (authLoading) {
        return;
      }

      const normalizedUserId = userId ?? null;
      if (previousUserId !== null && previousUserId !== normalizedUserId) {
        if (
          normalizedUserId === null &&
          unauthorizedResetRequestId === requestSequence
        ) {
          // Keep the active turn alive so it can scrub prior turns and show the auth prompt.
        } else {
          resetConversationState();
        }
      }

      previousUserId = normalizedUserId;

      if (pendingTurn) {
        const queuedTurn = pendingTurn;
        pendingTurn = null;
        void executeTurn(queuedTurn);
      }
    },
    sendMessage: (content, context) => runTurn(content, context, true),
    retryLastTurn: (context) => {
      const lastUserMessage = [...state.messages]
        .reverse()
        .find((message) => message.role === 'user');
      if (!lastUserMessage) {
        return false;
      }
      return runTurn(lastUserMessage.content, context, false, lastUserMessage.id);
    },
    clearConversation: () => {
      resetConversationState();
    },
    dispose: () => {
      requestSequence += 1;
      abortController?.abort();
      abortController = null;
      pendingTurn = null;
      unauthorizedResetRequestId = null;
      isResponding = false;
      state = { ...state, isResponding: false };
    },
  };
}
