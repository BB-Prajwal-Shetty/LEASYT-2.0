import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
} from 'react';
import { sendAssistantTurn } from './assistantService.js';

const AssistantContext = createContext(null);
const WELCOME_PROMPTS = [
  'Show books under ₹40/day',
  'Find camera gear',
  'How much is Atomic Habits for 3 days?',
];

function createConversationId() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `leasy-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function createWelcomeMessage() {
  return {
    id: 'welcome',
    role: 'assistant',
    content:
      'I can search the sample catalogue, compare listed daily rates, calculate illustrative rental costs, and explain demo policies. I cannot confirm live stock, delivery, bookings, or payments.',
    createdAt: new Date().toISOString(),
    isWelcome: true,
    suggestedPrompts: WELCOME_PROMPTS,
    productIds: [],
    sources: [],
  };
}

function createInitialMessages() {
  return [createWelcomeMessage()];
}

function createMessageId() {
  return typeof crypto !== 'undefined' && crypto.randomUUID
    ? crypto.randomUUID()
    : `message-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function AssistantProvider({ children }) {
  const [messages, setMessages] = useState(createInitialMessages);
  const [conversationId, setConversationId] = useState(createConversationId);
  const [isOpen, setIsOpen] = useState(false);
  const [isMinimized, setIsMinimized] = useState(false);
  const [isResponding, setIsResponding] = useState(false);
  const requestSequence = useRef(0);

  const runTurn = useCallback(
    async (content, context, appendUserMessage, excludedHistoryMessageId = null) => {
      const cleanContent = content.trim();
      if (!cleanContent || isResponding) return;

      const requestId = ++requestSequence.current;
      const userMessage = appendUserMessage
        ? {
            id: createMessageId(),
            role: 'user',
            content: cleanContent,
            createdAt: new Date().toISOString(),
          }
        : null;
      const baseMessages = appendUserMessage
        ? [...messages, userMessage]
        : messages.filter((message) => !message.isError);
      const requestHistory = baseMessages.filter(
        (message) =>
          message.id !== userMessage?.id &&
          message.id !== excludedHistoryMessageId
      );
      if (appendUserMessage) setMessages(baseMessages);
      setIsResponding(true);

      try {
        const startedAt = Date.now();
        const response = await sendAssistantTurn({
          conversationId,
          message: cleanContent,
          history: requestHistory.map(({ role, content: messageContent, productIds }) => ({
            role,
            content: messageContent,
            productIds,
          })),
          context,
        });
        await new Promise((resolve) =>
          setTimeout(resolve, Math.max(0, 260 - (Date.now() - startedAt)))
        );
        if (requestId !== requestSequence.current) return;
        if (response.conversationId) {
          setConversationId(response.conversationId);
        }
        setMessages([
          ...baseMessages,
          {
            id: createMessageId(),
            role: 'assistant',
            content: response.message,
            createdAt: new Date().toISOString(),
            productIds: response.productIds,
            estimateDays: response.estimateDays,
            allowAddToCart: response.allowAddToCart,
            sources: response.sources,
            suggestedPrompts: response.suggestedPrompts,
            intent: response.intent,
          },
        ]);
      } catch {
        if (requestId !== requestSequence.current) return;
        setMessages([
          ...baseMessages,
          {
            id: createMessageId(),
            role: 'assistant',
            content:
              'I couldn’t get a reply from the assistant service. No cart or booking changes were made. Please retry, or ask a different question.',
            createdAt: new Date().toISOString(),
            productIds: [],
            sources: [],
            suggestedPrompts: [],
            isError: true,
          },
        ]);
      } finally {
        if (requestId === requestSequence.current) setIsResponding(false);
      }
    },
    [conversationId, isResponding, messages]
  );

  const sendMessage = useCallback(
    (content, context) => runTurn(content, context, true),
    [runTurn]
  );

  const retryLastTurn = useCallback(
    (context) => {
      const lastUserMessage = [...messages]
        .reverse()
        .find((message) => message.role === 'user');
      if (lastUserMessage) {
        runTurn(lastUserMessage.content, context, false, lastUserMessage.id);
      }
    },
    [messages, runTurn]
  );

  const clearConversation = useCallback(() => {
    requestSequence.current += 1;
    setMessages(createInitialMessages());
    setConversationId(createConversationId());
    setIsResponding(false);
  }, []);

  const openAssistant = useCallback(() => {
    setIsMinimized(false);
    setIsOpen(true);
  }, []);

  const closeAssistant = useCallback(() => {
    setIsOpen(false);
    setIsMinimized(false);
  }, []);

  const minimizeAssistant = useCallback(() => {
    setIsOpen(false);
    setIsMinimized(true);
  }, []);

  const value = useMemo(
    () => ({
      messages,
      conversationId,
      isOpen,
      isMinimized,
      isResponding,
      sendMessage,
      retryLastTurn,
      clearConversation,
      openAssistant,
      closeAssistant,
      minimizeAssistant,
    }),
    [
      messages,
      conversationId,
      isOpen,
      isMinimized,
      isResponding,
      sendMessage,
      retryLastTurn,
      clearConversation,
      openAssistant,
      closeAssistant,
      minimizeAssistant,
    ]
  );

  return (
    <AssistantContext.Provider value={value}>
      {children}
    </AssistantContext.Provider>
  );
}

// oxlint-disable-next-line react/only-export-components
export function useAssistant() {
  const context = useContext(AssistantContext);
  if (!context) {
    throw new Error('useAssistant must be used within an AssistantProvider.');
  }
  return context;
}
