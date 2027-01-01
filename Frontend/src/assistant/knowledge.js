import { CATEGORIES, CATEGORY_LIST, PRODUCTS } from '../data/categoryData.js';
import { FAQS } from '../data/helpContent.js';
import { searchProducts } from '../utils/catalog.js';
import { classifyIntent } from './intents.js';
import {
  calculateItemDeposit,
  calculateItemRental,
  calculateRentalDuration,
  getRentalItemError,
  calculateCartTotals,
  toDateInputValue,
} from '../utils/cart.js';

const STOP_WORDS = new Set([
  'a', 'an', 'and', 'are', 'can', 'do', 'does', 'for', 'from', 'have', 'i',
  'in', 'is', 'it', 'me', 'my', 'of', 'on', 'or', 'please', 'the', 'to',
  'want', 'what', 'which', 'with', 'you', 'your', 'find', 'show', 'search',
  'recommend', 'suggest', 'need', 'looking', 'rent', 'rental', 'renting',
  'cheap', 'cheaper', 'cheapest', 'affordable', 'budget', 'under', 'below',
  'less', 'than', 'maximum', 'max', 'up', 'at', 'most', 'price', 'cost',
  'costs', 'much', 'quote', 'estimate', 'how', 'compare', 'comparison',
  'versus', 'vs', 'difference', 'between', 'please', 'day', 'days', 'night',
  'nights', 'another', 'alternative', 'alternatives', 'more', 'option',
  'options', 'best', 'product', 'products', 'item', 'items', 'add', 'cart',
  'basket', 'today', 'sample', 'something', 'work', 'works', 'working',
]);

const CATEGORY_ALIASES = {
  books: ['book', 'books', 'reading', 'study'],
  costumes: ['costume', 'costumes', 'clothes', 'clothing', 'outfit', 'outfits', 'dress', 'dresses', 'fashion', 'wear'],
  jewellery: ['jewellery', 'jewelry', 'jewel', 'jewels', 'accessory jewellery'],
  gadgets: ['gadget', 'gadgets', 'tech', 'electronic', 'electronics', 'gaming', 'camera gear'],
  accessories: ['accessory', 'accessories', 'travel gear', 'luggage'],
};

const USE_CASE_CATEGORIES = {
  bridal: ['costumes', 'jewellery'],
  bride: ['costumes', 'jewellery'],
  wedding: ['costumes', 'jewellery'],
  festive: ['costumes', 'jewellery'],
  occasion: ['costumes', 'jewellery'],
  party: ['costumes', 'jewellery', 'gadgets'],
  travel: ['accessories'],
  photography: ['gadgets', 'accessories'],
  camera: ['gadgets', 'accessories'],
  gaming: ['gadgets'],
  reading: ['books'],
  study: ['books'],
};

const INTENT_FAQ_IDS = {
  availability: 'faq-availability',
  rental_duration: 'faq-duration',
  deposit: 'faq-security-deposit',
  delivery: 'faq-delivery',
  payment: 'faq-payment-methods',
  booking: 'faq-booking-confirmation',
  how_it_works: 'faq-how-it-works',
  account_support: 'faq-account-required',
};

const RETURN_FAQ_TERMS = [
  { pattern: /\b(cancel(?:ling|led|s)?|cancellations?)\b/i, id: 'faq-cancellation' },
  { pattern: /\b(extend(?:ed|ing|s)?|extensions?)\b/i, id: 'faq-cancellation' },
  { pattern: /\b(damages?|damaged|inspection)\b/i, id: 'faq-damage' },
  { pattern: /\b(refund(?:s|ed|ing)?|deposits?)\b/i, id: 'faq-deposit-refund' },
  { pattern: /\b(returns?|returning|pickups?|pick-ups?|pick up)\b/i, id: 'faq-return' },
];

function normalizeText(value) {
  return value
    .toLocaleLowerCase()
    .replace(/[^a-z0-9₹]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ');
}

function getCategoryHints(query) {
  const normalized = normalizeText(query);
  const categories = new Set();
  for (const category of CATEGORY_LIST) {
    if (normalized.includes(category.name.toLocaleLowerCase())) {
      categories.add(category.slug);
    }
  }
  for (const [slug, aliases] of Object.entries(CATEGORY_ALIASES)) {
    if (aliases.some((alias) => normalized.includes(alias))) categories.add(slug);
  }
  for (const [term, slugs] of Object.entries(USE_CASE_CATEGORIES)) {
    if (new RegExp(`\\b${term}\\b`, 'i').test(normalized)) {
      slugs.forEach((slug) => categories.add(slug));
    }
  }
  return [...categories];
}

function getPriceCeiling(query) {
  const match = query.match(
    /\b(?:under|below|less than|at most|up to|maximum|max|budget(?: of)?)\s*₹?\s*(\d{1,6})\b/i
  );
  return match ? Number(match[1]) : null;
}

function getSearchTerms(query) {
  return normalizeText(query)
    .split(' ')
    .filter((term) => term.length > 2 && !STOP_WORDS.has(term) && !/^\d+$/.test(term));
}

export function hasCatalogMatch(query) {
  return (
    getSearchTerms(query).some((term) => searchProducts(term).length > 0) ||
    getCategoryHints(query).length > 0 ||
    findMentionedProducts(query).length > 0
  );
}

export function findMentionedProducts(query) {
  const normalizedQuery = normalizeText(query);
  return PRODUCTS.filter((product) => {
    const normalizedName = normalizeText(product.name);
    if (normalizedQuery.includes(normalizedName)) return true;
    const distinctiveTerms = normalizedName
      .split(' ')
      .filter((term) => term.length > 3 && !STOP_WORDS.has(term));
    return distinctiveTerms.some((term) =>
      new RegExp(`\\b${term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'i').test(normalizedQuery)
    );
  }).sort((a, b) => normalizeText(b.name).length - normalizeText(a.name).length);
}

export function searchCatalogProducts(query, { limit = 3, contextCategory } = {}) {
  const terms = getSearchTerms(query);
  const queryCategories = getCategoryHints(query);
  const categories = queryCategories.length
    ? queryCategories
    : contextCategory
      ? [contextCategory]
      : [];
  const priceCeiling = getPriceCeiling(query);
  const scores = new Map();

  for (const term of terms) {
    for (const product of searchProducts(term)) {
      scores.set(product.id, (scores.get(product.id) || 0) + 1);
    }
  }

  const exactMatches = findMentionedProducts(query);
  exactMatches.forEach((product, index) => {
    scores.set(product.id, (scores.get(product.id) || 0) + 100 - index);
  });

  let matches = PRODUCTS.filter((product) => {
    const inCategory = categories.length === 0 || categories.includes(product.category);
    const underBudget = priceCeiling === null || product.pricePerDay <= priceCeiling;
    const hasTextMatch = terms.length === 0 || scores.has(product.id);
    return inCategory && underBudget && hasTextMatch;
  });

  if (!matches.length && categories.length) {
    matches = PRODUCTS.filter(
      (product) =>
        categories.includes(product.category) &&
        (priceCeiling === null || product.pricePerDay <= priceCeiling)
    );
  }

  const preferLowerPrice =
    priceCeiling !== null || /\b(cheap|cheaper|cheapest|affordable|budget|lowest)\b/i.test(query);
  matches.sort((a, b) => {
    if (preferLowerPrice && a.pricePerDay !== b.pricePerDay) {
      return a.pricePerDay - b.pricePerDay;
    }
    return (scores.get(b.id) || 0) - (scores.get(a.id) || 0);
  });

  return matches.slice(0, limit);
}

export function getRentalDaysFromMessage(message, fallback = 1) {
  const dateMatches = message.match(/\b\d{4}-\d{2}-\d{2}\b/g);
  if (dateMatches?.length >= 2) {
    const datesAreValid = dateMatches.slice(0, 2).every((date) => {
      const timestamp = Date.parse(`${date}T00:00:00.000Z`);
      return (
        Number.isFinite(timestamp) &&
        new Date(timestamp).toISOString().slice(0, 10) === date
      );
    });
    if (
      !datesAreValid ||
      dateMatches[0] < toDateInputValue(new Date()) ||
      dateMatches[1] < dateMatches[0]
    ) {
      return 0;
    }
    const days = calculateRentalDuration(dateMatches[0], dateMatches[1]);
    return days <= 30 ? days : 31;
  }
  const dayMatch = message.match(/\b(\d{1,2})\s*(?:day|days|night|nights)\b/i);
  if (dayMatch) {
    const days = Number(dayMatch[1]);
    if (days < 1) return 0;
    return days <= 30 ? days : 31;
  }
  return Math.min(30, Math.max(1, fallback));
}

export function getProductRentalEstimate(product, days = 1) {
  const category = CATEGORIES[product.category];
  const item = {
    dailyPrice: product.pricePerDay,
    deposit: category?.sampleDeposit || 0,
    days,
    quantity: 1,
  };
  return {
    dailyPrice: product.pricePerDay,
    days,
    rentalTotal: calculateItemRental(item),
    sampleDeposit: calculateItemDeposit(item),
  };
}

export function getCartSummary(cartItems = []) {
  const invalidCount = cartItems.filter((item) => getRentalItemError(item)).length;
  const validItems = cartItems.filter((item) => !getRentalItemError(item));
  const totals = calculateCartTotals(validItems);
  return { invalidCount, validItems, totals };
}

function scoreFaq(faq, tokens) {
  const question = normalizeText(faq.question);
  const answer = normalizeText(faq.answer);
  return tokens.reduce(
    (score, token) =>
      score +
      (question.includes(token) ? 4 : 0) +
      (answer.includes(token) ? 1 : 0),
    0
  );
}

export function findRelevantFaq(message, intent) {
  if (intent === 'returns') {
    const matched = RETURN_FAQ_TERMS.find(({ pattern }) => pattern.test(message));
    if (matched) return FAQS.find((faq) => faq.id === matched.id) || null;
  }

  if (intent === 'account_support') {
    const accountFaqs = [
      { pattern: /\b(contact|email|phone|reach)\b/i, id: 'faq-contact' },
      { pattern: /\b(password|reset password|forgot password)\b/i, id: 'faq-password-help' },
      { pattern: /\b(profile|saved|storage|local)\b/i, id: 'faq-profile' },
      { pattern: /\b(government id|identity|id uploaded|id verified)\b/i, id: 'faq-government-id' },
    ];
    const matched = accountFaqs.find(({ pattern }) => pattern.test(message));
    if (matched) return FAQS.find((faq) => faq.id === matched.id) || null;
  }

  if (intent === 'booking') {
    const bookingFaqId = /\b(confirmed|confirmation|actually booked|reserved)\b/i.test(message)
      ? 'faq-booking-confirmation'
      : /\b(cart|add|dates)\b/i.test(message)
        ? 'faq-cart-dates'
        : 'faq-how-it-works';
    const bookingFaq = FAQS.find((faq) => faq.id === bookingFaqId);
    if (bookingFaq) return bookingFaq;
  }

  if (intent === 'deposit') {
    const depositFaqId =
      /\b(return(?:ed|s|ing)?|refund(?:s|ed|ing|able)?|back|release[d]?)\b/i.test(message)
        ? 'faq-deposit-refund'
        : 'faq-security-deposit';
    return FAQS.find((faq) => faq.id === depositFaqId) || null;
  }

  const preferredId = INTENT_FAQ_IDS[intent];
  if (preferredId) {
    const preferredFaq = FAQS.find((faq) => faq.id === preferredId);
    if (preferredFaq) return preferredFaq;
  }

  const tokens = getSearchTerms(message);
  if (!tokens.length) return null;
  const ranked = FAQS.map((faq) => ({ faq, score: scoreFaq(faq, tokens) }))
    .sort((a, b) => b.score - a.score);
  return ranked[0]?.score > 0 ? ranked[0].faq : null;
}

export function getProductCategory(product) {
  return CATEGORIES[product.category] || null;
}

/**
 * Look up an existing Help Centre FAQ answer without using hardcoded products.
 * Used only as a safe fallback for general platform/policy queries when the
 * RAG knowledge base has no match yet or Ollama is unavailable.
 */
const PERSONAL_TRANSACTION_STATUS_PATTERN = new RegExp(
  [
    String.raw`\b(my|our)\b.{0,55}\b(orders?|bookings?|payments?|transactions?|refund(?:s|ed)?|returns?|cancellations?|cancel(?:led|ed)?|deliver(?:y|ies)|requests?|(?:security\s+)?deposits?)\b`,
    String.raw`\b(did i|have i|will i|when will (?:i|my|our)|where is (?:my|our)|where are (?:my|our)|what(?:'s| is| are) the status of (?:my|our)|check (?:my|our)|show (?:my|our)|track (?:my|our))\b.{0,55}\b(orders?|bookings?|payments?|transactions?|refund(?:s|ed)?|returns?|cancellations?|cancel(?:led|ed)?|deliver(?:y|ies)|requests?|(?:security\s+)?deposits?)\b`,
    String.raw`\b(has|have|was|were|is)\s+(my|our|the)\s+(order|booking|payment|refund|cancellation|return|extension|delivery|security\s+deposit|deposit)\s+(been\s+)?(approved|rejected|processed|completed|captured|paid|failed|cancelled|canceled|refunded|returned|delivered|pending|confirmed)\b`,
    String.raw`\bORD-\d{8}-[A-F0-9]{8}\b`,
  ].join('|'),
  'i'
);

export function isPersonalTransactionStatusQuery(message) {
  return typeof message === 'string' && PERSONAL_TRANSACTION_STATUS_PATTERN.test(message);
}

export function findHelpCentreFallback(message) {
  if (typeof message !== 'string' || !message.trim() || !Array.isArray(FAQS)) {
    return null;
  }

  const localIntent = classifyIntent(message);
  if (isPersonalTransactionStatusQuery(message)) {
    return null;
  }
  if (
    localIntent === 'recommend_products' ||
    localIntent === 'compare_products' ||
    localIntent === 'cart_summary' ||
    localIntent === 'add_to_cart'
  ) {
    return null;
  }

  if (localIntent === 'greeting') {
    return {
      answer:
        'Hello! I’m Jinjurli, your LEASYT rental companion. Ask me to find rental products, compare active listings, explain platform policies, or (when signed in) check your orders, payments, and refund status.',
      source: { label: 'Help Centre', href: '/help' },
      intent: 'greeting',
    };
  }

  const faq = findRelevantFaq(message, localIntent);
  if (!faq) {
    return null;
  }

  return {
    answer: faq.answer,
    source: {
      label: `FAQ · ${faq.question}`,
      href: faq.id === 'faq-contact' ? '/contact' : '/faqs',
    },
    intent: localIntent,
  };
}
