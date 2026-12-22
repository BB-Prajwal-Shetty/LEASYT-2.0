import { PRODUCTS } from '../data/categoryData.js';
import { answerWithLocalKnowledge } from './localAgent.js';

const API_BASE_URL = import.meta.env?.VITE_ASSISTANT_API_URL?.trim().replace(/\/+$/, '');
const MAX_HISTORY_MESSAGES = 16;

export const ASSISTANT_SERVICE_MODE = API_BASE_URL ? 'backend' : 'local';

function isInternalPath(path) {
  return typeof path === 'string' && path.startsWith('/') && !path.startsWith('//');
}

export function normalizeBackendResponse(payload, request) {
  if (!payload || typeof payload.message !== 'string' || !payload.message.trim()) {
    throw new Error('The assistant service returned an invalid response.');
  }
  const knownProductIds = new Set(PRODUCTS.map((product) => product.id));
  const productIds = Array.isArray(payload.productIds)
    ? payload.productIds.filter(
        (id) => typeof id === 'string' && knownProductIds.has(id)
      )
    : [];
  const sources = Array.isArray(payload.sources)
    ? payload.sources
        .filter((source) => source && typeof source.label === 'string')
        .map((source) => ({
          label: source.label.slice(0, 100),
          href: isInternalPath(source.href) ? source.href : null,
        }))
    : [];
  return {
    conversationId:
      typeof payload.conversationId === 'string'
        ? payload.conversationId
        : request.conversationId,
    message: payload.message.trim().slice(0, 6000),
    intent: typeof payload.intent === 'string' ? payload.intent : 'backend_response',
    productIds,
    estimateDays:
      Number.isInteger(payload.estimateDays) && payload.estimateDays >= 1
        ? Math.min(payload.estimateDays, 30)
        : null,
    allowAddToCart: payload.allowAddToCart === true,
    sources,
    suggestedPrompts: Array.isArray(payload.suggestedPrompts)
      ? payload.suggestedPrompts
          .filter((prompt) => typeof prompt === 'string')
          .slice(0, 4)
          .map((prompt) => prompt.slice(0, 120))
      : [],
  };
}

function createBackendRequest(request) {
  return {
    schemaVersion: 1,
    conversationId: request.conversationId,
    message: request.message,
    history: (request.history || [])
      .filter(
        (message) =>
          (message.role === 'user' || message.role === 'assistant') &&
          typeof message.content === 'string'
      )
      .slice(-MAX_HISTORY_MESSAGES)
      .map(({ role, content }) => ({ role, content: content.slice(0, 6000) })),
    context: {
      locale: 'en-IN',
      currentProductId: request.context?.currentProduct?.id || null,
      route: request.context?.route || '/',
      cartItems: (request.context?.cartItems || []).slice(0, 30).map((item) => ({
        productId: item.id,
        name: item.name,
        category: item.category,
        dailyPrice: item.dailyPrice,
        deposit: item.deposit,
        days: item.days,
        quantity: item.quantity,
        startDate: item.startDate,
      })),
    },
  };
}

export async function sendAssistantTurn(request, { signal } = {}) {
  if (!API_BASE_URL) {
    return answerWithLocalKnowledge(request);
  }

  const response = await fetch(`${API_BASE_URL}/v1/assistant/turn`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(createBackendRequest(request)),
    signal,
  });
  if (!response.ok) {
    throw new Error(`Assistant service returned HTTP ${response.status}.`);
  }
  return normalizeBackendResponse(await response.json(), request);
}
