import { apiRequest, readStoredAuthToken } from '../services/api.js';
import { classifyIntent } from './intents.js';
import {
  findHelpCentreFallback,
  isPersonalTransactionStatusQuery,
} from './knowledge.js';

// Limits mirrored from Backend/app/core/ai_config.py and Backend/app/schemas/assistant.py
export const MAX_INPUT_LENGTH = 1000;
export const MAX_HISTORY_MESSAGES = 10;
export const MAX_HISTORY_MESSAGE_LENGTH = 1500;
export const MAX_HISTORY_TOTAL_CHARS = 8000;
export const ASSISTANT_REQUEST_TIMEOUT_MS = 30000;

export const ASSISTANT_SERVICE_MODE = 'backend';

const CART_SUMMARY_PATTERN =
  /\b(my cart|cart contents|cart total|show (?:me )?(?:my )?cart|what(?:'s| is) in (?:(?:my|the) )?cart|items in (?:the )?cart)\b/i;

const CONTEXTUAL_RECOMMENDATION_PATTERN =
  /\b(similar|related|alternatives?|like this|other options?|cheaper options?)\b/i;

const PERSONAL_OR_POLICY_GUARD_PATTERN =
  /\b(my orders?|order status|payments?|refunds?|cancellations?|return requests?|extension requests?|(?:security\s+)?deposits?|policy|policies|compare|vs\.?|versus)\b/i;

function isInternalPath(path) {
  return typeof path === 'string' && path.startsWith('/') && !path.startsWith('//');
}

function hasUnsafeUrlChars(value) {
  for (let idx = 0; idx < value.length; idx += 1) {
    const code = value.charCodeAt(idx);
    if (code <= 0x1f || code === 0x7f || code === 0x5c) {
      return true;
    }
  }
  return false;
}

export function isSafeImageUrl(url) {
  if (typeof url !== 'string') {
    return false;
  }
  const trimmed = url.trim();
  if (!trimmed || hasUnsafeUrlChars(trimmed)) {
    return false;
  }
  if (trimmed.startsWith('/')) {
    return !trimmed.startsWith('//');
  }
  try {
    const parsed = new URL(trimmed);
    return (
      (parsed.protocol === 'https:' || parsed.protocol === 'http:') &&
      Boolean(parsed.hostname)
    );
  } catch {
    return false;
  }
}

export function parseNonNegativeMoney(value) {
  if (typeof value === 'number') {
    return Number.isFinite(value) && value >= 0 ? value : null;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value.trim());
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
  }
  return null;
}

function formatCurrency(amount) {
  if (!Number.isFinite(amount)) {
    return '₹0';
  }
  return `₹${amount.toLocaleString('en-IN')}`;
}

/**
 * Read only the customer JWT token; never reads admin session tokens.
 */
export function readCustomerAccessToken() {
  return readStoredAuthToken();
}

function normalizeProductImages(images, productName) {
  if (!Array.isArray(images)) {
    return [];
  }

  const valid = images
    .map((image) => {
      if (!image || typeof image !== 'object') {
        return null;
      }
      const rawUrl = image.image_url ?? image.imageUrl;
      if (!isSafeImageUrl(rawUrl)) {
        return null;
      }
      const rawAlt = image.alt_text ?? image.altText;
      const rawOrder = image.display_order ?? image.displayOrder;
      return {
        imageUrl: rawUrl.trim(),
        altText:
          typeof rawAlt === 'string' && rawAlt.trim()
            ? rawAlt.trim()
            : productName,
        displayOrder:
          typeof rawOrder === 'number' && Number.isFinite(rawOrder)
            ? rawOrder
            : Number.MAX_SAFE_INTEGER,
        isPrimary: Boolean(image.is_primary ?? image.isPrimary),
      };
    })
    .filter(Boolean);

  valid.sort((a, b) => {
    if (a.isPrimary !== b.isPrimary) {
      return a.isPrimary ? -1 : 1;
    }
    return a.displayOrder - b.displayOrder;
  });

  return valid;
}

export function resolveProductPrimaryImage(product) {
  if (!product || typeof product !== 'object') {
    return null;
  }
  if (isSafeImageUrl(product.primaryImage)) {
    return product.primaryImage.trim();
  }
  const normalizedName =
    typeof product.name === 'string' && product.name.trim()
      ? product.name.trim()
      : 'Product';
  const valid = normalizeProductImages(product.images, normalizedName);
  return valid[0]?.imageUrl || null;
}

export function parseProductCardData(product) {
  if (!product || typeof product !== 'object' || Array.isArray(product)) {
    return null;
  }

  const productName =
    typeof product.name === 'string' ? product.name.trim() : '';
  if (!productName) {
    return null;
  }

  const rawDailyPrice =
    product.dailyPrice !== undefined
      ? product.dailyPrice
      : product.daily_rental_price;
  const dailyPrice = parseNonNegativeMoney(rawDailyPrice);
  if (dailyPrice === null) {
    return null;
  }

  const rawDeposit =
    product.deposit !== undefined ? product.deposit : product.security_deposit;
  let deposit = null;
  if (rawDeposit !== undefined && rawDeposit !== null) {
    deposit = parseNonNegativeMoney(rawDeposit);
    if (deposit === null) {
      return null;
    }
  }

  const rawQuantity =
    product.availableQuantity !== undefined
      ? product.availableQuantity
      : product.available_quantity;
  let availableQuantity = null;
  if (rawQuantity !== undefined && rawQuantity !== null) {
    if (!Number.isInteger(rawQuantity) || rawQuantity < 0) {
      return null;
    }
    availableQuantity = rawQuantity;
  }

  const productSlug =
    typeof product.slug === 'string' && product.slug.trim()
      ? product.slug.trim()
      : '';

  const categoryLabel =
    typeof product.categoryName === 'string' && product.categoryName.trim()
      ? product.categoryName.trim()
      : typeof product.category_name === 'string' && product.category_name.trim()
        ? product.category_name.trim()
        : '';

  return {
    name: productName,
    slug: productSlug,
    href: productSlug ? `/products/${encodeURIComponent(productSlug)}` : '/search',
    categoryLabel,
    dailyPrice,
    deposit,
    availableQuantity,
    imageUrl: resolveProductPrimaryImage(product),
  };
}

export function normalizeProduct(rawProduct) {
  const card = parseProductCardData(rawProduct);
  if (!card || !card.slug) {
    return null;
  }

  const id =
    typeof rawProduct.id === 'string' && rawProduct.id.trim()
      ? rawProduct.id.trim()
      : card.slug;

  const images = normalizeProductImages(rawProduct.images, card.name);
  const attributes = Array.isArray(rawProduct.attributes)
    ? rawProduct.attributes
        .filter(
          (attr) =>
            attr &&
            typeof attr.name === 'string' &&
            typeof attr.value === 'string'
        )
        .map((attr) => ({
          name: attr.name.trim(),
          value: attr.value.trim(),
        }))
    : [];

  return {
    id,
    name: card.name,
    slug: card.slug,
    description:
      typeof rawProduct.description === 'string' && rawProduct.description.trim()
        ? rawProduct.description.trim()
        : null,
    dailyPrice: card.dailyPrice,
    deposit: card.deposit,
    categoryName: card.categoryLabel,
    categorySlug:
      typeof rawProduct.category_slug === 'string' && rawProduct.category_slug.trim()
        ? rawProduct.category_slug.trim()
        : typeof rawProduct.categorySlug === 'string'
          ? rawProduct.categorySlug.trim()
          : '',
    images,
    primaryImage: card.imageUrl,
    primaryImageAlt: images[0]?.altText || card.name,
    attributes,
    availableQuantity: card.availableQuantity,
  };
}

function buildSuggestedPrompts(intent, status, hasToken) {
  if (status === 'no_results') {
    return [
      'Show all gadgets for rent',
      'Find books under ₹100/day',
      'How does LEASYT work?',
    ];
  }

  switch (intent) {
    case 'product_search':
    case 'product_details':
    case 'product_recommendation':
    case 'product_comparison':
      return [
        'Show featured rentals',
        'How is the security deposit handled?',
        'What is the rental duration limit?',
      ];
    case 'customer_order_query':
    case 'payment_status':
    case 'refund_status':
    case 'customer_request_status':
      return [
        'Show my recent orders',
        'What is my payment status?',
        'How do returns work?',
      ];
    case 'knowledge_query':
      return [
        'Browse gadgets for rent',
        'How do refunds work?',
        hasToken ? 'Show my recent orders' : 'How does delivery work?',
      ];
    default:
      return [
        'Find books for rent',
        'Recommend camera gear',
        hasToken ? 'Show my recent orders' : 'How does LEASYT work?',
      ];
  }
}

function normalizeBackendSources(rawSources, customerData) {
  const sources = [];
  const seenLabels = new Set();

  if (Array.isArray(rawSources)) {
    for (const source of rawSources) {
      if (!source || typeof source !== 'object') {
        continue;
      }

      if (typeof source.document === 'string' && source.document.trim()) {
        const pageNum = Number.isInteger(source.page) && source.page >= 1 ? source.page : null;
        const section =
          typeof source.section === 'string' && source.section.trim()
            ? source.section.trim()
            : null;
        const label = [
          source.document.trim(),
          pageNum !== null ? `Page ${pageNum}` : null,
          section,
        ]
          .filter(Boolean)
          .join(' · ')
          .slice(0, 120);

        if (label && !seenLabels.has(label)) {
          seenLabels.add(label);
          sources.push({
            label,
            document: source.document.trim(),
            page: pageNum,
            section,
            score: typeof source.score === 'number' ? source.score : null,
            href: null,
          });
        }
        continue;
      }

      if (typeof source.label === 'string' && source.label.trim()) {
        const label = source.label.trim().slice(0, 120);
        if (!seenLabels.has(label)) {
          seenLabels.add(label);
          sources.push({
            label,
            href: isInternalPath(source.href) ? source.href : null,
          });
        }
      }
    }
  }

  const orders = Array.isArray(customerData?.orders) ? customerData.orders : [];
  for (const order of orders.slice(0, 3)) {
    if (!order?.id || !order?.order_reference) {
      continue;
    }
    const label = `Order ${order.order_reference}`.slice(0, 120);
    if (!seenLabels.has(label)) {
      seenLabels.add(label);
      sources.push({
        label,
        href: `/orders/${encodeURIComponent(order.id)}`,
      });
    }
  }

  const hasOtherCustomerRecords =
    orders.length === 0 &&
    ((Array.isArray(customerData?.payments) && customerData.payments.length > 0) ||
      (Array.isArray(customerData?.refunds) && customerData.refunds.length > 0) ||
      (Array.isArray(customerData?.requests) && customerData.requests.length > 0));

  if (hasOtherCustomerRecords && !seenLabels.has('View My Orders')) {
    sources.push({
      label: 'View My Orders',
      href: '/my-orders',
    });
  }

  return sources;
}

/**
 * Serialize a frontend turn into the strict Backend AssistantTurnRequest shape
 * (`extra="forbid"`, max 10 history turns, <=1500 chars each, <=8000 total chars).
 */
export function createBackendRequest(request) {
  const cleanMessage =
    typeof request?.message === 'string' ? request.message.trim() : '';
  if (!cleanMessage) {
    throw new Error('Please enter a message before sending.');
  }
  if (cleanMessage.length > MAX_INPUT_LENGTH) {
    throw new Error(
      `Messages must be ${MAX_INPUT_LENGTH} characters or fewer.`
    );
  }

  const rawHistory = Array.isArray(request?.history) ? request.history : [];
  const boundedRecent = rawHistory
    .filter(
      (entry) =>
        entry &&
        (entry.role === 'user' || entry.role === 'assistant') &&
        !entry.isWelcome &&
        !entry.isError &&
        !entry.requiresAuth &&
        typeof entry.content === 'string' &&
        entry.content.trim() !== ''
    )
    .slice(-MAX_HISTORY_MESSAGES)
    .map((entry) => ({
      role: entry.role,
      content: entry.content.trim().slice(0, MAX_HISTORY_MESSAGE_LENGTH),
    }));

  // Drop oldest messages if combined history characters exceed backend budget.
  let totalChars = boundedRecent.reduce(
    (sum, entry) => sum + entry.content.length,
    0
  );
  while (boundedRecent.length > 0 && totalChars > MAX_HISTORY_TOTAL_CHARS) {
    const removed = boundedRecent.shift();
    totalChars -= removed.content.length;
  }

  return {
    message: cleanMessage,
    history: boundedRecent,
    model_tier: request?.modelTier === 'complex' ? 'complex' : 'standard',
  };
}

/**
 * Normalize Backend AssistantTurnResponse into frontend assistant message state.
 */
export function normalizeBackendResponse(payload, request = {}) {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    const error = new Error('The assistant service returned an invalid response.');
    error.isMalformedResponse = true;
    throw error;
  }

  const answer =
    typeof payload.answer === 'string' ? payload.answer.trim() : '';
  if (!answer) {
    const error = new Error('The assistant service returned an empty response.');
    error.isMalformedResponse = true;
    throw error;
  }

  const products = Array.isArray(payload.products)
    ? payload.products.map(normalizeProduct).filter(Boolean)
    : [];

  const customerData =
    payload.customer_data && typeof payload.customer_data === 'object'
      ? payload.customer_data
      : null;

  const intent =
    typeof payload.intent === 'string' && payload.intent.trim()
      ? payload.intent.trim()
      : 'unknown';

  const status =
    typeof payload.status === 'string' && payload.status.trim()
      ? payload.status.trim()
      : 'ok';

  return {
    conversationId: request.conversationId,
    message: answer.slice(0, 6000),
    intent,
    status,
    grounded: Boolean(payload.grounded),
    model: typeof payload.model === 'string' ? payload.model : null,
    products,
    customerData,
    sources: normalizeBackendSources(payload.sources, customerData),
    suggestedPrompts: buildSuggestedPrompts(
      intent,
      status,
      Boolean(request.hasToken)
    ),
    requiresAuth: false,
  };
}

function isContextualRecommendationMessage(message, context) {
  if (!context?.currentProductSlug) {
    return false;
  }
  if (PERSONAL_OR_POLICY_GUARD_PATTERN.test(message)) {
    return false;
  }
  return CONTEXTUAL_RECOMMENDATION_PATTERN.test(message);
}

function getRecommendationModeFromMessage(message) {
  if (/\b(alternatives?|cheaper|other options?)\b/i.test(message)) {
    return 'alternative';
  }
  if (/\brelated\b/i.test(message)) {
    return 'related';
  }
  return 'similar';
}

function isLiveCartSummaryMessage(message) {
  if (!CART_SUMMARY_PATTERN.test(message)) {
    return false;
  }
  return !/\b(order|payment|refund|cancellation|deposit|policy)\b/i.test(message);
}

function isGeneralKnowledgeFallbackEligible(message) {
  if (isPersonalTransactionStatusQuery(message)) {
    return false;
  }
  if (PERSONAL_OR_POLICY_GUARD_PATTERN.test(message)) {
    const localIntent = classifyIntent(message);
    return (
      localIntent === 'returns' ||
      localIntent === 'deposit' ||
      localIntent === 'delivery' ||
      localIntent === 'payment' ||
      localIntent === 'rental_duration' ||
      localIntent === 'booking' ||
      localIntent === 'how_it_works' ||
      localIntent === 'account_support' ||
      localIntent === 'knowledge_query'
    );
  }
  const localIntent = classifyIntent(message);
  return (
    localIntent !== 'recommend_products' &&
    localIntent !== 'compare_products' &&
    localIntent !== 'cart_summary' &&
    localIntent !== 'add_to_cart'
  );
}

function isInactiveAccountError(err) {
  const detailText =
    typeof err?.detail === 'string'
      ? err.detail
      : typeof err?.message === 'string'
        ? err.message
        : '';
  return /\binactive\b/i.test(detailText);
}

function createForbiddenResponse(err, request, { hasToken, onUnauthorized }) {
  if (isInactiveAccountError(err)) {
    if (hasToken) {
      onUnauthorized?.();
    }
    return {
      conversationId: request.conversationId,
      message:
        'Your LEASYT customer account is currently inactive, so account-specific actions are unavailable. Please contact support for assistance.',
      intent: 'auth_required',
      status: 'clarification',
      grounded: false,
      model: null,
      products: [],
      customerData: null,
      sources: [{ label: 'Contact Support', href: '/contact' }],
      suggestedPrompts: ['Browse gadgets for rent', 'How does LEASYT work?'],
      requiresAuth: false,
    };
  }

  const detailMessage =
    typeof err?.message === 'string' && err.message.trim()
      ? err.message.trim()
      : 'You do not have permission to access this resource.';
  return {
    conversationId: request.conversationId,
    message: detailMessage,
    intent: 'authorization_error',
    status: 'forbidden',
    grounded: false,
    model: null,
    products: [],
    customerData: null,
    sources: [{ label: 'Help Centre', href: '/help' }],
    suggestedPrompts: ['Browse gadgets for rent', 'How does LEASYT work?'],
    requiresAuth: false,
  };
}

function createAuthPromptResponse(request, { sessionExpired = false } = {}) {
  return {
    conversationId: request.conversationId,
    message: sessionExpired
      ? 'Your customer session expired or is no longer valid. Please sign in again to check your orders, payments, refunds, or submitted requests.'
      : 'Please sign in to your LEASYT customer account to check your orders, payments, refunds, or submitted requests.',
    intent: 'auth_required',
    status: 'clarification',
    grounded: false,
    model: null,
    products: [],
    customerData: null,
    sources: [
      {
        label: 'Sign in to LEASYT',
        href: '/login',
      },
    ],
    suggestedPrompts: [
      'Show books under ₹100/day',
      'Find gadgets for rent',
      'How do returns work?',
    ],
    requiresAuth: true,
  };
}

async function handleLiveCartSummary({ request, token, signal, onUnauthorized }) {
  if (!token) {
    return {
      conversationId: request.conversationId,
      message:
        'Please sign in to your LEASYT customer account to view your saved rental cart.',
      intent: 'auth_required',
      status: 'clarification',
      grounded: false,
      model: null,
      products: [],
      customerData: null,
      sources: [{ label: 'Sign in to LEASYT', href: '/login' }],
      suggestedPrompts: ['Browse gadgets for rent', 'How does checkout work?'],
      requiresAuth: true,
    };
  }

  try {
    const cart = await apiRequest('/cart', { token, signal });
    const items = Array.isArray(cart?.items) ? cart.items : [];
    if (items.length === 0) {
      return {
        conversationId: request.conversationId,
        message: 'Your rental cart is currently empty.',
        intent: 'cart_summary',
        status: 'no_results',
        grounded: true,
        model: null,
        products: [],
        customerData: null,
        sources: [
          { label: 'Open cart', href: '/cart' },
          { label: 'Search products', href: '/search' },
        ],
        suggestedPrompts: ['Show gadgets for rent', 'Find books for rent'],
        requiresAuth: false,
      };
    }

    const lines = items.slice(0, 5).map((item) => {
      const name = item?.product?.name || 'Rental item';
      const days = item?.rental_duration_days || 1;
      const qty = item?.quantity || 1;
      return `${name}: ${qty} × ${days} ${days === 1 ? 'day' : 'days'}`;
    });
    const subtotal = parseNonNegativeMoney(cart?.rental_subtotal) ?? 0;
    const deposit = parseNonNegativeMoney(cart?.security_deposit_total) ?? 0;
    const estimatedTotal = parseNonNegativeMoney(cart?.estimated_total) ?? 0;

    return {
      conversationId: request.conversationId,
      message:
        `Your rental cart currently has ${cart.item_count || items.length} unit(s): ${lines.join('; ')}. ` +
        `Estimated rental subtotal: ${formatCurrency(subtotal)}; listed security deposit estimate: ${formatCurrency(deposit)} ` +
        `(illustrative estimate only — the demo does not collect a deposit or hold funds, so no deposit refund applies unless an amount was actually collected); ` +
        `estimated total (excluding delivery): ${formatCurrency(estimatedTotal)}.`,
      intent: 'cart_summary',
      status: 'ok',
      grounded: true,
      model: null,
      products: [],
      customerData: null,
      sources: [{ label: 'Open Rental Cart', href: '/cart' }],
      suggestedPrompts: [
        'Show my recent orders',
        'How does delivery work?',
        'How is the security deposit handled?',
      ],
      requiresAuth: false,
    };
  } catch (err) {
    if (err?.status === 401) {
      onUnauthorized?.();
      return createAuthPromptResponse(request, { sessionExpired: true });
    }
    if (err?.status === 403) {
      return createForbiddenResponse(err, request, {
        hasToken: Boolean(token),
        onUnauthorized,
      });
    }
    throw err;
  }
}

async function tryContextualProductRecommendations({
  cleanMessage,
  request,
  signal,
  hasToken,
}) {
  const slug = request?.context?.currentProductSlug;
  if (!slug) {
    return null;
  }

  try {
    const sourceProduct = await apiRequest(`/products/${encodeURIComponent(slug)}`, {
      signal,
    });

    if (
      !sourceProduct?.id ||
      typeof sourceProduct.name !== 'string' ||
      !sourceProduct.name.trim()
    ) {
      return null;
    }

    const mode = getRecommendationModeFromMessage(cleanMessage);
    const recResponse = await apiRequest(
      `/products/${encodeURIComponent(sourceProduct.id)}/recommendations?mode=${mode}&limit=4`,
      { signal }
    );

    const rawItems = Array.isArray(recResponse?.items) ? recResponse.items : [];
    const products = rawItems
      .map((entry) => normalizeProduct(entry?.product))
      .filter(Boolean);

    if (products.length === 0) {
      const sourceHref =
        typeof sourceProduct.slug === 'string' && sourceProduct.slug.trim()
          ? `/products/${encodeURIComponent(sourceProduct.slug.trim())}`
          : '/search';
      return {
        conversationId: request.conversationId,
        message: `I could not find any active, in-stock ${mode} products for ${sourceProduct.name} right now.`,
        intent: 'product_recommendation',
        status: 'no_results',
        grounded: false,
        model: null,
        products: [],
        customerData: null,
        sources: [
          {
            label: `Back to ${sourceProduct.name}`,
            href: sourceHref,
          },
        ],
        suggestedPrompts: buildSuggestedPrompts(
          'product_recommendation',
          'no_results',
          hasToken
        ),
        requiresAuth: false,
      };
    }

    return {
      conversationId: request.conversationId,
      message: `Here are ${products.length} active ${mode} rental option(s) for ${sourceProduct.name}. Displayed availability is informational only and does not guarantee booking or reservation.`,
      intent: 'product_recommendation',
      status: 'ok',
      grounded: true,
      model: null,
      products,
      customerData: null,
      sources: [],
      suggestedPrompts: buildSuggestedPrompts(
        'product_recommendation',
        'ok',
        hasToken
      ),
      requiresAuth: false,
    };
  } catch (err) {
    if (signal?.aborted || err?.name === 'AbortError') {
      throw err;
    }
    return null;
  }
}

export async function fetchAssistantHealth({ signal } = {}) {
  return apiRequest('/assistant/health', { signal });
}

export async function sendAssistantTurn(
  request,
  { signal, onUnauthorized } = {}
) {
  const payload = createBackendRequest(request);
  const cleanMessage = payload.message;
  const token = readCustomerAccessToken();
  const hasToken = Boolean(token);

  const timeoutController = new AbortController();
  let timedOut = false;

  const onCallerAbort = () => timeoutController.abort();
  if (signal) {
    if (signal.aborted) {
      const abortError = new Error('Assistant request was cancelled.');
      abortError.name = 'AbortError';
      throw abortError;
    }
    signal.addEventListener('abort', onCallerAbort, { once: true });
  }

  const timeoutId = setTimeout(() => {
    timedOut = true;
    timeoutController.abort();
  }, ASSISTANT_REQUEST_TIMEOUT_MS);

  try {
    if (isLiveCartSummaryMessage(cleanMessage)) {
      return await handleLiveCartSummary({
        request,
        token,
        signal: timeoutController.signal,
        onUnauthorized,
      });
    }

    if (isContextualRecommendationMessage(cleanMessage, request?.context)) {
      const contextual = await tryContextualProductRecommendations({
        cleanMessage,
        request,
        signal: timeoutController.signal,
        hasToken,
      });
      if (contextual) {
        return contextual;
      }
    }

    const backendPayload = await apiRequest('/assistant/turn', {
      method: 'POST',
      token,
      body: payload,
      signal: timeoutController.signal,
    });

    const normalized = normalizeBackendResponse(backendPayload, {
      ...request,
      hasToken,
    });

    // When policy knowledge PDFs are not yet indexed for a general question,
    // check existing verified Help Centre FAQs before returning a bare no-evidence message.
    if (
      normalized.intent === 'knowledge_query' &&
      normalized.status === 'no_evidence'
    ) {
      const faqFallback = findHelpCentreFallback(cleanMessage);
      if (faqFallback) {
        return {
          ...normalized,
          message: faqFallback.answer,
          sources: faqFallback.source ? [faqFallback.source] : normalized.sources,
        };
      }
    }

    return normalized;
  } catch (err) {
    if (signal?.aborted) {
      const abortError = new Error('Assistant request was cancelled.');
      abortError.name = 'AbortError';
      throw abortError;
    }

    if (err?.status === 401) {
      if (hasToken) {
        onUnauthorized?.();
      }
      return createAuthPromptResponse(request, { sessionExpired: hasToken });
    }

    if (err?.status === 403) {
      return createForbiddenResponse(err, request, { hasToken, onUnauthorized });
    }

    if (err?.status === 429) {
      const rateLimitMessage =
        typeof err.message === 'string' && err.message.trim()
          ? err.message.trim()
          : 'Too many assistant requests. Please wait a moment before trying again.';
      throw new Error(rateLimitMessage);
    }

    if (err?.status === 413 || err?.status === 422) {
      const validationMessage =
        typeof err.message === 'string' && err.message.trim()
          ? err.message.trim()
          : 'Your request could not be processed. Try shortening your message or adjusting your filters.';
      throw new Error(validationMessage);
    }

    const isExplicitOutage =
      timedOut ||
      err?.isNetworkError === true ||
      err?.status === 502 ||
      err?.status === 503 ||
      err?.status === 504;

    if (isExplicitOutage && isGeneralKnowledgeFallbackEligible(cleanMessage)) {
      const faqFallback = findHelpCentreFallback(cleanMessage);
      if (faqFallback) {
        const fallbackSources = [];
        if (faqFallback.source) {
          fallbackSources.push(faqFallback.source);
        }
        if (faqFallback.source?.href !== '/help') {
          fallbackSources.push({ label: 'Help Centre', href: '/help' });
        }

        return {
          conversationId: request?.conversationId,
          message: faqFallback.answer,
          intent: faqFallback.intent || 'knowledge_query',
          status: 'ok',
          grounded: false,
          model: null,
          products: [],
          customerData: null,
          sources: fallbackSources,
          suggestedPrompts: buildSuggestedPrompts('knowledge_query', 'ok', hasToken),
          requiresAuth: false,
        };
      }
    }

    if (timedOut) {
      throw new Error(
        'The assistant request timed out. No cart or booking changes were made. Please try again.'
      );
    }

    if (isExplicitOutage) {
      throw new Error(
        'I couldn’t reach the assistant service right now. No cart or booking changes were made. Please try again.'
      );
    }

    if (typeof err?.status === 'number') {
      if (err.status >= 500) {
        throw new Error(
          'The assistant service hit an unexpected server error. No cart or booking changes were made. Please try again.'
        );
      }
      const httpMessage =
        typeof err.message === 'string' && err.message.trim()
          ? err.message.trim()
          : 'The assistant request could not be completed. No cart or booking changes were made.';
      throw new Error(httpMessage);
    }

    throw err instanceof Error
      ? err
      : new Error('An unexpected error occurred in the assistant client.');
  } finally {
    clearTimeout(timeoutId);
    if (signal) {
      signal.removeEventListener('abort', onCallerAbort);
    }
  }
}