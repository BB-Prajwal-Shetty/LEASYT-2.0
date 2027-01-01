import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import { useAuth } from '../context/AuthContext.jsx';
import { sendAssistantTurn } from './assistantService.js';
import { createAssistantCoordinator } from './assistantState.js';

const AssistantContext = createContext(null);

export function AssistantProvider({ children }) {
  const { user, loading: authLoading, logout } = useAuth();
  const [coordinator] = useState(() =>
    createAssistantCoordinator({
      sendTurn: sendAssistantTurn,
    })
  );
  const [conversationState, setConversationState] = useState(() =>
    coordinator.getState()
  );
  const [isOpen, setIsOpen] = useState(false);
  const [isMinimized, setIsMinimized] = useState(false);

  useEffect(() => {
    coordinator.setCallbacks({
      onLogout: logout,
      onStateChange: setConversationState,
    });
  }, [coordinator, logout]);

  // Sync auth state, preserve guest->login continuity, protect customer privacy on logout/switch,
  // and flush any turn submitted while initial session validation was still running.
  useEffect(() => {
    coordinator.handleAuthChange({
      authLoading,
      userId: user?.id ?? null,
    });
  }, [authLoading, coordinator, user]);

  useEffect(() => {
    return () => {
      coordinator.dispose();
    };
  }, [coordinator]);

  const sendMessage = useCallback(
    (content, context) => coordinator.sendMessage(content, context),
    [coordinator]
  );

  const retryLastTurn = useCallback(
    (context) => coordinator.retryLastTurn(context),
    [coordinator]
  );

  const clearConversation = useCallback(() => {
    coordinator.clearConversation();
  }, [coordinator]);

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
      messages: conversationState.messages,
      conversationId: conversationState.conversationId,
      isOpen,
      isMinimized,
      isResponding: conversationState.isResponding,
      sendMessage,
      retryLastTurn,
      clearConversation,
      openAssistant,
      closeAssistant,
      minimizeAssistant,
    }),
    [
      conversationState.messages,
      conversationState.conversationId,
      isOpen,
      isMinimized,
      conversationState.isResponding,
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
