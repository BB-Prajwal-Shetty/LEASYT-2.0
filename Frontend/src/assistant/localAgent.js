import { classifyIntent } from './intents.js';
import {
  findMentionedProducts,
  findRelevantFaq,
  hasCatalogMatch,
  getCartSummary,
  getProductRentalEstimate,
  getRentalDaysFromMessage,
  searchCatalogProducts,
} from './knowledge.js';
import { PRODUCTS } from '../data/categoryData.js';

function formatCurrency(value) {
  return `₹${value.toLocaleString('en-IN')}`;
}

function getLatestRecommendedIds(history = []) {
  const latestAssistant = [...history]
    .reverse()
    .find((message) => message.role === 'assistant' && message.productIds?.length);
  return latestAssistant?.productIds || [];
}

function getComparisonProducts(message, history) {
  const mentioned = findMentionedProducts(message);
  if (mentioned.length >= 2) return mentioned.slice(0, 2);

  const comparisonParts = message.split(/\s+(?:vs\.?|versus|and)\s+/i);
  if (comparisonParts.length >= 2) {
    const matches = comparisonParts
      .map((part) => searchCatalogProducts(part, { limit: 1 })[0])
      .filter(Boolean);
    if (new Set(matches.map((product) => product.id)).size >= 2) {
      return [...new Map(matches.map((product) => [product.id, product])).values()].slice(0, 2);
    }
  }

  const recentIds = getLatestRecommendedIds(history);
  if (recentIds.length >= 2) return recentIds
    .map((id) => PRODUCTS.find((product) => product.id === id))
    .filter(Boolean)
    .slice(0, 2);
  return [];
}

function getQuickPrompts(intent) {
  const prompts = {
    recommend_products: ['Show books under ₹40/day', 'Find camera gear', 'Compare Atomic Habits and Deep Work'],
    add_to_cart: ['Show me another option', 'How is rental duration calculated?'],
    pricing: ['How does the sample deposit work?', 'What is in my cart?'],
    deposit: ['What does checkout include?', 'How do refunds work in this demo?'],
    delivery: ['Which payment methods can I select?', 'How do returns work?'],
    payment: ['Are bookings confirmed?', 'What is the sample deposit?'],
    returns: ['How does the demo booking work?', 'Contact support'],
    booking: ['What is saved in my cart?', 'Are products live and available?'],
    compare_products: ['Show the lowest-priced books', 'Find camera gear'],
    default: ['Find a product for me', 'Explain rental charges', 'How does LEASYT work?'],
  };
  return prompts[intent] || prompts.default;
}

function productSource(product) {
  return {
    type: 'catalog',
    id: product.id,
    label: 'Sample catalogue',
    href: `/products/${product.id}`,
  };
}

function getCurrentProduct(message, context) {
  const mentioned = findMentionedProducts(message);
  return mentioned[0] || context.currentProduct || null;
}

function productSearchReply(message, intent, context) {
  if (intent === 'add_to_cart' && !hasCatalogMatch(message)) {
    return {
      message:
        'To add something to your demo cart, open a product, choose its rental dates and quantity, then use Add to Cart. Tell me a product name or category and I can show a one-day option; I will only add it if you explicitly select that card action.',
      productIds: [],
      sources: [{ type: 'page', label: 'Browse the sample catalogue', href: '/categories/books' }],
      suggestedPrompts: ['Add Atomic Habits to my cart', 'Find camera gear'],
    };
  }

  const currentProduct = getCurrentProduct(message, context);
  const isAlternativeRequest =
    /\b(another|alternative|alternatives|more|option|options)\b/i.test(message);
  const previousIds = getLatestRecommendedIds(context.history || []);
  const previousProduct = PRODUCTS.find((product) => product.id === previousIds[0]);
  const products = searchCatalogProducts(message, {
    limit: isAlternativeRequest ? PRODUCTS.length : 4,
    contextCategory: isAlternativeRequest
      ? previousProduct?.category || currentProduct?.category
      : currentProduct?.category || previousProduct?.category,
  });
  const filteredProducts = isAlternativeRequest
    ? products.filter(
        (product) =>
          product.id !== currentProduct?.id && !previousIds.includes(product.id)
      )
    : products;

  if (!filteredProducts.length && intent === 'add_to_cart') {
    return {
      message:
        'To add something to your demo cart, open a product, choose its rental dates and quantity, then use Add to Cart. Tell me a product name and I can show a one-day option; I will only add it if you explicitly select that card action.',
      productIds: [],
      sources: [{ type: 'page', label: 'Browse the sample catalogue', href: '/categories/books' }],
      suggestedPrompts: ['Add Atomic Habits to my cart', 'Find camera gear'],
    };
  }

  if (!filteredProducts.length && isAlternativeRequest && currentProduct) {
    const alternatives = searchCatalogProducts('', {
      limit: PRODUCTS.length,
      contextCategory: currentProduct.category,
    }).filter(
      (product) =>
        product.id !== currentProduct.id && !previousIds.includes(product.id)
    );
    filteredProducts.push(...alternatives.slice(0, 4));
  }

  const recommendations = isAlternativeRequest
    ? filteredProducts.slice(0, 4)
    : filteredProducts;

  if (!recommendations.length) {
    return {
      message:
        'I couldn’t match that request to a listing in the current sample catalogue. Try a product name or one of the catalogue categories: Books, Costumes, Jewellery, Gadgets, or Accessories. The catalogue does not include verified product specifications or live availability.',
      productIds: [],
      sources: [{ type: 'catalog', label: 'Sample catalogue', href: '/search' }],
      suggestedPrompts: getQuickPrompts('recommend_products'),
    };
  }

  const productIds = recommendations.map((product) => product.id);
  const budgetMatch = message.match(
    /\b(?:under|below|less than|at most|up to|maximum|max|budget(?: of)?)\s*₹?\s*(\d{1,6})\b/i
  );
  const oneCategory =
    new Set(recommendations.map((product) => product.categoryLabel)).size === 1;
  const categoryLabel = oneCategory ? recommendations[0].categoryLabel : '';
  const budgetNote = budgetMatch
    ? ` at or below ₹${Number(budgetMatch[1]).toLocaleString('en-IN')}/day`
    : '';
  const categoryNote = categoryLabel ? ` in ${categoryLabel}` : '';
  const bestNote = /\b(best|top|popular)\b/i.test(message)
    ? ' The catalogue has no popularity, ratings, or quality data, so I cannot verify a “best” option.'
    : '';
  const lead = intent === 'add_to_cart'
    ? 'Here are matching sample listings. To add one, use the explicit one-day action on its card; it starts today with quantity one. For different dates or duration, open product details first.'
    : `Here are matching catalogue listings${categoryNote}${budgetNote}. They include only listed category and daily price; condition, detailed specifications, and availability are not verified.${bestNote}`;

  return {
    message: lead,
    productIds,
    allowAddToCart: intent === 'add_to_cart',
    sources: recommendations.map(productSource),
    suggestedPrompts: getQuickPrompts(intent),
  };
}

function compareReply(message, history) {
  const products = getComparisonProducts(message, history);
  if (products.length < 2) {
    const suggestions = searchCatalogProducts(message, { limit: 4 });
    return {
      message:
        'I can compare catalogue names, categories, and sample daily rental rates. Tell me the two product names, or choose two of the suggestions below. The catalogue has no verified condition, specification, or rating data to compare.',
      productIds: suggestions.map((product) => product.id),
      sources: suggestions.map(productSource),
      suggestedPrompts: ['Compare Atomic Habits and Deep Work', 'Compare Canon EOS R and GoPro Hero'],
    };
  }

  const details = products
    .map((product) => `${product.name} (${product.categoryLabel}) — ${formatCurrency(product.pricePerDay)}/day`)
    .join('; ');
  return {
    message:
      `Catalogue comparison by listed sample daily rate: ${details}. ` +
      'These rates are illustrative. The catalogue does not contain verified product condition, detailed specifications, ratings, or availability.',
    productIds: products.map((product) => product.id),
    sources: products.map(productSource),
    suggestedPrompts: ['How much for 3 days?', 'Show a lower-priced alternative'],
  };
}

function pricingReply(message, context) {
  const days = getRentalDaysFromMessage(message, context.cartItems?.[0]?.days || 1);
  if (days < 1) {
    return {
      message:
        'That date range is invalid for a rental estimate. Use valid dates starting today or later, set the end date on or after the start date, and keep the inclusive rental period between 1 and 30 days.',
      productIds: [],
      sources: [{ type: 'faq', label: 'Rental duration FAQ', href: '/faqs' }],
      suggestedPrompts: ['How are rental dates calculated?', 'How much is Atomic Habits for 3 days?'],
    };
  }
  if (days > 30) {
    return {
      message:
        'The current demo supports rental periods of up to 30 days. Choose a shorter period to see a sample estimate; dates and prices do not confirm availability or a booking.',
      productIds: [],
      sources: [{ type: 'faq', label: 'Rental duration FAQ', href: '/faqs' }],
      suggestedPrompts: ['How much is Atomic Habits for 3 days?', 'How are rental dates calculated?'],
    };
  }
  const products = searchCatalogProducts(message, {
    limit: 3,
    contextCategory: context.currentProduct?.category,
  });
  if (!products.length) {
    return {
      message:
        'Rental estimates use the catalogue daily rate multiplied by the inclusive number of rental days. A category-level sample deposit is shown separately; it is not collected. Share a product name to see its current catalogue estimate.',
      productIds: [],
      sources: [{ type: 'faq', label: 'Rental pricing FAQ', href: '/faqs' }],
      suggestedPrompts: ['How much is Atomic Habits for 3 days?', 'What does the sample deposit mean?'],
    };
  }

  const lines = products.map((product) => {
    const estimate = getProductRentalEstimate(product, days);
    return `${product.name}: ${formatCurrency(estimate.rentalTotal)} sample rent ` +
      `(${formatCurrency(estimate.dailyPrice)} × ${days} inclusive ${days === 1 ? 'day' : 'days'}), ` +
      `plus a ${formatCurrency(estimate.sampleDeposit)} sample deposit estimate.`;
  });
  const durationNote =
    /\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\s*(?:day|days|night|nights)\b/i.test(message)
      ? ''
      : 'Since you did not specify a duration, these are one-day examples. ';
  return {
    message:
      `${lines.join('\n')}\n\n${durationNote}Estimates are for one item and exclude any cart delivery estimate. ` +
      'The deposit is illustrative and not collected; availability, final charges, and booking are not confirmed.',
    productIds: products.map((product) => product.id),
    estimateDays: days,
    sources: products.map(productSource),
    suggestedPrompts: ['Show product details and choose dates', 'Explain the sample deposit'],
  };
}

function durationReply(message, context) {
  const product = getCurrentProduct(message, context);
  const days = getRentalDaysFromMessage(message, context.cartItems?.[0]?.days || 1);
  const explicitDuration =
    /\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\s*(?:day|days|night|nights)\b/i.test(message);
  if (days < 1) {
    return {
      message:
        'That date range is invalid for an estimate. Rental dates must be valid calendar dates starting today or later, with the end date on or after the start date.',
      productIds: product ? [product.id] : [],
      sources: [{ type: 'faq', label: 'Rental duration FAQ', href: '/faqs' }],
      suggestedPrompts: ['How are rental dates calculated?', 'Open product details'],
    };
  }
  if (days > 30) {
    return {
      message:
        'The current demo supports rental periods of up to 30 days. Select a shorter range on a product page; both the start and end dates count toward the displayed duration.',
      productIds: product ? [product.id] : [],
      sources: [{ type: 'faq', label: 'Rental duration FAQ', href: '/faqs' }],
      suggestedPrompts: ['How much is this for 3 days?', 'Open product details'],
    };
  }
  const base =
    'Rental dates are inclusive, so both the start and end dates count. The current demo permits up to 30 days per rental selection; changing the dates changes the sample rent estimate.';
  if (!product || !explicitDuration) {
    return {
      message: `${base} Tell me a product name and a duration if you would like a sample price calculation.`,
      productIds: [],
      sources: [{ type: 'faq', label: 'Rental duration FAQ', href: '/faqs' }],
      suggestedPrompts: ['How much is Atomic Habits for 3 days?', 'What is in my cart?'],
    };
  }
  const estimate = getProductRentalEstimate(product, days);
  return {
    message:
      `${base}\nFor ${product.name}, ${days} inclusive ${days === 1 ? 'day' : 'days'} at ` +
      `${formatCurrency(estimate.dailyPrice)}/day gives a ${formatCurrency(estimate.rentalTotal)} sample rental estimate. ` +
      `The sample deposit is ${formatCurrency(estimate.sampleDeposit)} separately and is not collected.`,
    productIds: [product.id],
    estimateDays: days,
    sources: [productSource(product), { type: 'faq', label: 'Rental duration FAQ', href: '/faqs' }],
    suggestedPrompts: ['Open product details', 'How do I add an item to my cart?'],
  };
}

function cartReply(cartItems = []) {
  if (!cartItems.length) {
    return {
      message:
        'Your demo cart is empty. Browse a sample product, choose its rental dates and quantity, then add it from the product details page. Cart contents stay in this browser.',
      productIds: [],
      sources: [{ type: 'page', label: 'Browse products', href: '/categories/books' }],
      suggestedPrompts: ['Show books', 'Find camera gear', 'How does checkout work?'],
    };
  }

  const { invalidCount, validItems, totals } = getCartSummary(cartItems);
  if (!validItems.length) {
    return {
      message:
        `Your cart has ${cartItems.length} saved ${cartItems.length === 1 ? 'entry' : 'entries'}, but their rental details need review before a reliable estimate can be shown. Open the cart to check dates and quantities. This is demo data only.`,
      productIds: [],
      sources: [{ type: 'page', label: 'Review cart', href: '/cart' }],
      suggestedPrompts: ['How are rental dates calculated?', 'How does checkout work?'],
    };
  }

  const itemLines = validItems.slice(0, 5).map((item) =>
    `${item.name}: ${item.quantity} × ${item.days} ${item.days === 1 ? 'day' : 'days'}`
  );
  const unresolved = invalidCount
    ? `\n${invalidCount} other ${invalidCount === 1 ? 'entry needs' : 'entries need'} date or quantity review in the cart.`
    : '';
  return {
    message:
      `Your saved demo cart has ${totals.totalItemCount} item(s) in ${validItems.length} rental line(s): ${itemLines.join('; ')}.\n` +
      `Sample rental subtotal: ${formatCurrency(totals.rentalSubtotal)}; sample deposit estimate: ${formatCurrency(totals.totalSecurityDeposit)}; ` +
      `demo delivery estimate: ${formatCurrency(totals.deliveryFee)}; estimated total: ${formatCurrency(totals.estimatedTotalPayable)}.` +
      `${unresolved}\nThese are local prototype estimates only; no booking or payment is submitted.`,
    productIds: [],
    sources: [{ type: 'page', label: 'Open cart', href: '/cart' }],
    suggestedPrompts: ['How is the rental total calculated?', 'How do I change rental dates?'],
  };
}

function faqReply(message, intent) {
  const faq = findRelevantFaq(message, intent);
  if (faq) {
    return {
      message: faq.answer,
      productIds: [],
      sources: [{
        type: 'faq',
        id: faq.id,
        label: `FAQ · ${faq.question}`,
        href: faq.id === 'faq-contact' ? '/contact' : '/faqs',
      }],
      suggestedPrompts: getQuickPrompts(intent),
    };
  }
  return {
    message:
      'I don’t have verified information for that detail in the current LEASYT prototype. I can help search the sample catalogue or explain its demo rental estimates, deposits, checkout, delivery, and return limitations.',
    productIds: [],
    sources: [{ type: 'page', label: 'Help Centre', href: '/help' }],
    suggestedPrompts: getQuickPrompts('default'),
  };
}

export function answerWithLocalKnowledge(request) {
  const message = request.message.trim();
  const context = request.context || {};
  const intent = classifyIntent(message);
  let response;

  if (intent === 'greeting') {
    response = {
      message:
        'Hello! I’m Jinjurli, your smart rental companion for LEASYT. I can search the sample catalogue, calculate illustrative rental costs, and explain how the demo cart and policies work. I’m a local knowledge prototype, not a live AI service, and I can’t confirm stock or bookings.',
      productIds: [],
      sources: [],
      suggestedPrompts: getQuickPrompts('default'),
    };
  } else if (intent === 'compare_products') {
    response = compareReply(message, request.history || []);
  } else if (intent === 'add_to_cart' || intent === 'recommend_products') {
    response = productSearchReply(message, intent, {
      ...context,
      history: request.history || [],
    });
  } else if (intent === 'pricing') {
    response = /\b(cart|basket)\b/i.test(message)
      ? cartReply(context.cartItems || [])
      : pricingReply(message, context);
  } else if (intent === 'rental_duration') {
    response = durationReply(message, context);
  } else if (intent === 'cart_summary') {
    response = cartReply(context.cartItems || []);
  } else {
    response = faqReply(message, intent);
  }

  return {
    conversationId: request.conversationId,
    message: response.message,
    intent,
    productIds: response.productIds || [],
    estimateDays: response.estimateDays || null,
    allowAddToCart: response.allowAddToCart || false,
    sources: response.sources || [],
    suggestedPrompts: response.suggestedPrompts || getQuickPrompts(intent),
  };
}
