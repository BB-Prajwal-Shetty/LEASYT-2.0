import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  ArrowUp,
  ChevronDown,
  Clock3,
  MessageSquareText,
  RotateCcw,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext.jsx';
import { useAssistant } from '../assistant/AssistantContext.jsx';
import { fetchAssistantHealth } from '../assistant/assistantService.js';
import AssistantProductCard from './AssistantProductCard.jsx';
import mascot from '../assets/Jinjurli.webp';
import './AIAssistantButton.css';

function formatTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString('en-IN', {
    hour: 'numeric',
    minute: '2-digit',
  });
}

function getAssistantModeLabel(healthState) {
  if (!healthState || typeof healthState !== 'object') {
    return 'LEASYT Assistant · Live Catalogue & Support';
  }
  if (healthState.status === 'disabled') {
    return 'AI service disabled · Help Centre fallback';
  }
  if (healthState.ready === true) {
    return 'Live assistant · catalogue, orders & AI policies';
  }
  return 'Live catalogue & orders · AI docs unavailable';
}

function AssistantMessage({ message, isLatest, onSuggestedPrompt, onRetry }) {
  const products = Array.isArray(message.products) ? message.products : [];

  if (message.isWelcome) {
    return (
      <section className="ai-welcome" aria-label="Welcome to Jinjurli, your smart rental companion">
        <div className="ai-welcome__mascot-wrap">
          <img className="ai-welcome__mascot" src={mascot} alt="Jinjurli, a friendly silver and teal robotic puppy" />
          <span className="ai-welcome__sparkle ai-welcome__sparkle--one" aria-hidden="true">
            <Sparkles size={16} />
          </span>
          <span className="ai-welcome__sparkle ai-welcome__sparkle--two" aria-hidden="true">
            <Sparkles size={12} />
          </span>
        </div>
        <p className="ai-welcome__eyebrow">YOUR SMART RENTAL COMPANION</p>
        <h2>Hi, I’m Jinjurli.</h2>
        <p className="ai-welcome__copy">{message.content}</p>
        <div className="ai-prompt-list" aria-label="Suggested questions">
          {message.suggestedPrompts.map((prompt) => (
            <button
              className="ai-prompt-chip"
              key={prompt}
              type="button"
              onClick={() => onSuggestedPrompt(prompt)}
            >
              {prompt}
            </button>
          ))}
        </div>
        <p className="ai-welcome__privacy">
          <Clock3 size={13} aria-hidden="true" />
          Conversation stays in this page session.
        </p>
      </section>
    );
  }

  return (
    <article
      className={`ai-message ai-message--${message.role} ${message.isError ? 'is-error' : ''}`}
      aria-label={message.role === 'user' ? 'Your message' : 'Jinjurli reply'}
    >
      {message.role === 'assistant' && (
        <img className="ai-message__avatar" src={mascot} alt="" />
      )}
      <div className="ai-message__body">
        <div className="ai-message__bubble">
          <p>{message.content}</p>
        </div>
        <span className="ai-message__time">{formatTime(message.createdAt)}</span>
        {message.isError && (
          <button
            type="button"
            className="ai-retry"
            onClick={onRetry}
            aria-label="Retry the last assistant response"
          >
            <RotateCcw size={14} aria-hidden="true" />
            Try again
          </button>
        )}
        {message.sources?.length > 0 && (
          <div className="ai-sources" aria-label="Answer sources">
            {message.sources.map((source, index) => (
              source.href ? (
                <Link
                  className="ai-source"
                  key={`${source.label}-${index}`}
                  to={source.href}
                >
                  {source.label}
                </Link>
              ) : (
                <span className="ai-source" key={`${source.label}-${index}`}>
                  {source.label}
                </span>
              )
            ))}
          </div>
        )}
        {products.length > 0 && (
          <div className="ai-product-list" aria-label="Recommended products">
            {products.map((product) => (
              <AssistantProductCard
                key={product.id || product.slug}
                product={product}
              />
            ))}
          </div>
        )}
        {isLatest && message.suggestedPrompts?.length > 0 && !message.isError && (
          <div className="ai-prompt-list ai-prompt-list--follow-up" aria-label="Follow-up suggestions">
            {message.suggestedPrompts.map((prompt) => (
              <button
                className="ai-prompt-chip"
                key={prompt}
                type="button"
                onClick={() => onSuggestedPrompt(prompt)}
              >
                {prompt}
              </button>
            ))}
          </div>
        )}
      </div>
    </article>
  );
}

function AIAssistantButton() {
  const location = useLocation();
  const { user } = useAuth();
  const {
    messages,
    isOpen,
    isMinimized,
    isResponding,
    sendMessage,
    retryLastTurn,
    clearConversation,
    openAssistant,
    closeAssistant,
    minimizeAssistant,
  } = useAssistant();
  const [input, setInput] = useState('');
  const [healthState, setHealthState] = useState(null);
  const launcherFocusRafRef = useRef(null);
  const wasRespondingRef = useRef(false);
  const launcherRef = useRef(null);
  const inputRef = useRef(null);
  const panelRef = useRef(null);
  const messagesRef = useRef(null);
  const bottomRef = useRef(null);

  const currentProductSlug = useMemo(() => {
    const match = location.pathname.match(/^\/products\/([^/]+)$/);
    if (!match) return null;
    try {
      return decodeURIComponent(match[1]);
    } catch {
      return match[1];
    }
  }, [location.pathname]);

  const getContext = () => ({
    route: location.pathname,
    currentProductSlug,
  });

  useEffect(() => {
    return () => {
      if (launcherFocusRafRef.current !== null) {
        window.cancelAnimationFrame(launcherFocusRafRef.current);
        launcherFocusRafRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if (!isOpen) {
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    fetchAssistantHealth({ signal: controller.signal })
      .then((data) => {
        if (!isActive || controller.signal.aborted) return;
        if (data && typeof data === 'object' && !Array.isArray(data)) {
          setHealthState(data);
        }
      })
      .catch(() => {
        if (!isActive || controller.signal.aborted) return;
        // Leave default mode label when health endpoint is unreachable.
        setHealthState(null);
      });

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) {
      return undefined;
    }
    if (launcherFocusRafRef.current !== null) {
      window.cancelAnimationFrame(launcherFocusRafRef.current);
      launcherFocusRafRef.current = null;
    }
    const frameId = window.requestAnimationFrame(() => inputRef.current?.focus());
    return () => window.cancelAnimationFrame(frameId);
  }, [isOpen]);

  useEffect(() => {
    const finishedResponding = wasRespondingRef.current && !isResponding;
    wasRespondingRef.current = isResponding;
    if (!isOpen || !finishedResponding) {
      return undefined;
    }
    if (
      document.activeElement &&
      panelRef.current?.contains(document.activeElement)
    ) {
      return undefined;
    }
    const frameId = window.requestAnimationFrame(() => inputRef.current?.focus());
    return () => window.cancelAnimationFrame(frameId);
  }, [isOpen, isResponding]);

  useEffect(() => {
    if (!isOpen) return;
    if (messages.length === 1 && !isResponding) {
      messagesRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [isOpen, isResponding, messages]);

  const scheduleLauncherFocus = () => {
    if (launcherFocusRafRef.current !== null) {
      window.cancelAnimationFrame(launcherFocusRafRef.current);
    }
    launcherFocusRafRef.current = window.requestAnimationFrame(() => {
      launcherFocusRafRef.current = null;
      launcherRef.current?.focus();
    });
  };

  const submitMessage = (content) => {
    const message = (content ?? input).trim();
    if (!message || isResponding) return;
    const accepted = sendMessage(message, getContext());
    if (accepted && content === undefined) {
      setInput('');
    }
  };

  const handleClose = () => {
    closeAssistant();
    scheduleLauncherFocus();
  };

  const handleClearConversation = () => {
    clearConversation();
    setInput('');
  };

  const handleMinimize = () => {
    minimizeAssistant();
    scheduleLauncherFocus();
  };

  const handlePanelKeyDown = (event) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      handleClose();
      return;
    }
    if (event.key !== 'Tab' || !panelRef.current) return;

    const focusable = [...panelRef.current.querySelectorAll(
      'button:not(:disabled), textarea:not(:disabled), a[href]'
    )];
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (!panelRef.current.contains(document.activeElement)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    } else if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  const handleComposerKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      submitMessage();
    }
  };

  const latestAssistantId = [...messages]
    .reverse()
    .find((message) => message.role === 'assistant')?.id;

  return (
    <>
      {isOpen && (
        <>
          <div
            className="ai-assistant-backdrop"
            aria-hidden="true"
            onClick={handleClose}
          />
          <section
            id="leasyt-ai-panel"
            className="ai-assistant-panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby="ai-assistant-title"
            aria-describedby="ai-assistant-mode"
            ref={panelRef}
            onKeyDown={handlePanelKeyDown}
          >
            <header className="ai-assistant-header">
              <div className="ai-assistant-header__identity">
                <span className="ai-assistant-header__avatar-wrap">
                  <img src={mascot} alt="" className="ai-assistant-header__avatar" />
                  <span className="ai-assistant-header__online" aria-hidden="true" />
                </span>
                <div>
                  <p className="ai-assistant-header__eyebrow">LEASYT ASSISTANT</p>
                  <h2 id="ai-assistant-title" aria-label="Jinjurli – Your Smart Rental Companion">
                    Jinjurli
                  </h2>
                  <p id="ai-assistant-mode" className="ai-assistant-header__mode">
                    {getAssistantModeLabel(healthState)}
                  </p>
                </div>
              </div>
              <div className="ai-assistant-header__controls">
                <button
                  type="button"
                  onClick={handleClearConversation}
                  aria-label="Clear conversation"
                  title="Clear conversation"
                >
                  <Trash2 size={17} aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={handleMinimize}
                  aria-label="Minimize assistant"
                  title="Minimize"
                >
                  <ChevronDown size={19} aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={handleClose}
                  aria-label="Close assistant"
                  title="Close"
                >
                  <X size={19} aria-hidden="true" />
                </button>
              </div>
            </header>

            <div className="ai-assistant-context">
              <Sparkles size={14} aria-hidden="true" />
              <span>
                {user
                  ? 'Grounded in LEASYT’s catalogue, docs & your orders'
                  : 'Grounded in LEASYT’s active catalogue & Help Centre'}
              </span>
            </div>

            <div
              className="ai-assistant-messages"
              role="log"
              aria-live="polite"
              aria-relevant="additions text"
              ref={messagesRef}
            >
              {messages.map((message) => (
                <AssistantMessage
                  key={message.id}
                  message={message}
                  isLatest={message.id === latestAssistantId}
                  onSuggestedPrompt={submitMessage}
                  onRetry={() => retryLastTurn(getContext())}
                />
              ))}
              {isResponding && (
                <div className="ai-typing-row" role="status" aria-label="Jinjurli is thinking">
                  <img src={mascot} alt="" className="ai-message__avatar ai-typing-avatar" />
                  <div className="ai-typing-bubble">
                    <span />
                    <span />
                    <span />
                    <span className="ai-typing-label">Jinjurli is thinking</span>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>

            <form
              className="ai-assistant-composer"
              aria-label="Send a message to Jinjurli"
              onSubmit={(event) => {
                event.preventDefault();
                submitMessage();
              }}
            >
              <div className="ai-assistant-composer__box">
                <textarea
                  ref={inputRef}
                  rows="1"
                  maxLength={1000}
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  onKeyDown={handleComposerKeyDown}
                  placeholder={
                    user
                      ? 'Ask about products, policies, or your orders…'
                      : 'Ask about products, daily rates, or policies…'
                  }
                  aria-label="Message Jinjurli"
                  disabled={isResponding}
                />
                <button
                  type="submit"
                  disabled={!input.trim() || isResponding}
                  aria-label="Send message"
                >
                  {isResponding ? (
                    <span className="ai-send-spinner" aria-hidden="true" />
                  ) : (
                    <ArrowUp size={19} aria-hidden="true" />
                  )}
                </button>
              </div>
              <p className="ai-assistant-composer__hint">
                Enter to send · Shift + Enter for a new line
              </p>
            </form>
          </section>
        </>
      )}

      {isMinimized ? (
        <button
          ref={launcherRef}
          type="button"
          className="ai-assistant-minimized"
          onClick={openAssistant}
          aria-label="Restore minimized Jinjurli conversation"
        >
          <img src={mascot} alt="" />
          <span>Jinjurli</span>
          <MessageSquareText size={17} aria-hidden="true" />
        </button>
      ) : (
        <button
          ref={launcherRef}
          type="button"
          className={`ai-assistant-launcher ${isOpen ? 'is-hidden' : ''}`}
          onClick={openAssistant}
          aria-label="Ask Jinjurli, your smart rental companion"
          aria-expanded={isOpen}
          aria-controls="leasyt-ai-panel"
          title="Ask Jinjurli"
          tabIndex={isOpen ? -1 : 0}
        >
          <span className="ai-assistant-launcher__halo" aria-hidden="true" />
          <img src={mascot} alt="" />
          <span className="ai-assistant-launcher__label">
            <Sparkles size={13} aria-hidden="true" />
            Ask Jinjurli
          </span>
        </button>
      )}
    </>
  );
}

export default AIAssistantButton;