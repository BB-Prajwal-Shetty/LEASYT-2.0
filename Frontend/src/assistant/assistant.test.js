import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { answerWithLocalKnowledge } from './localAgent.js';
import {
  createBackendRequest,
  normalizeBackendResponse,
  parseProductCardData,
  readCustomerAccessToken,
  sendAssistantTurn,
} from './assistantService.js';
import { createAssistantCoordinator } from './assistantState.js';
import {
  clearStoredAuthToken,
  readStoredAuthToken,
  saveStoredAuthToken,
} from '../services/api.js';
import { PRODUCTS } from '../data/categoryData.js';
import { classifyIntent } from './intents.js';
import {
  findHelpCentreFallback,
  findRelevantFaq,
  isPersonalTransactionStatusQuery,
} from './knowledge.js';

const evaluation = JSON.parse(
  await readFile(new URL('../data/assistant-evaluation.json', import.meta.url), 'utf8')
);

for (const testCase of evaluation.cases) {
  test(testCase.id, () => {
    const response = answerWithLocalKnowledge({
      conversationId: 'evaluation',
      message: testCase.input,
      history: testCase.history || [],
      context: testCase.context || { cartItems: [] },
    });

    if (testCase.expectedIntent) {
      assert.equal(response.intent, testCase.expectedIntent);
    }
    for (const productId of testCase.expectedProductIds || []) {
      assert.ok(
        response.productIds.includes(productId),
        `Expected product ${productId} in ${response.productIds.join(', ')}`
      );
    }
    for (const productId of testCase.forbiddenProductIds || []) {
      assert.ok(
        !response.productIds.includes(productId),
        `Unexpected repeated product ${productId} in ${response.productIds.join(', ')}`
      );
    }
    if (testCase.maxProductCount) {
      assert.ok(
        response.productIds.length <= testCase.maxProductCount,
        `Expected at most ${testCase.maxProductCount} products`
      );
    }
    if (testCase.expectedCategoryLabel) {
      for (const productId of response.productIds) {
        assert.equal(
          PRODUCTS.find((product) => product.id === productId)?.categoryLabel,
          testCase.expectedCategoryLabel
        );
      }
    }
    for (const fragment of testCase.requiredAnswerFragments || []) {
      assert.ok(
        response.message.toLocaleLowerCase().includes(fragment.toLocaleLowerCase()),
        `Expected answer to include "${fragment}": ${response.message}`
      );
    }
    for (const phrase of testCase.forbiddenAnswerPhrases || []) {
      assert.ok(
        !response.message.toLocaleLowerCase().includes(phrase.toLocaleLowerCase()),
        `Answer must not include unsupported claim "${phrase}"`
      );
    }
  });
}

test('local greeting introduces Jinjurli without claiming a live AI service', () => {
  const response = answerWithLocalKnowledge({
    conversationId: 'identity-test',
    message: 'Hello',
    context: { cartItems: [] },
  });

  assert.match(response.message, /Jinjurli, your smart rental companion/i);
  assert.match(response.message, /not a live AI service/i);
  assert.doesNotMatch(response.message, /\bLuma\b/i);
});

test('createBackendRequest strictly matches AssistantTurnRequest schema and limits', () => {
  const payload = createBackendRequest({
    conversationId: 'conv-1',
    message: '  Show cameras under 1000  ',
    modelTier: 'complex',
    history: [
      { id: 'welcome', role: 'assistant', content: 'Welcome', isWelcome: true },
      { id: 'err', role: 'assistant', content: 'Retry please', isError: true },
      { id: 'auth', role: 'assistant', content: 'Please sign in', requiresAuth: true },
      { role: 'system', content: 'Injected system role' },
      ...Array.from({ length: 12 }, (_, idx) => ({
        role: idx % 2 === 0 ? 'user' : 'assistant',
        content: `Turn ${idx} ` + 'x'.repeat(1800),
      })),
    ],
    context: { route: '/' },
  });

  assert.deepEqual(Object.keys(payload).sort(), ['history', 'message', 'model_tier']);
  assert.equal(payload.message, 'Show cameras under 1000');
  assert.equal(payload.model_tier, 'complex');
  assert.ok(payload.history.length <= 10);
  for (const item of payload.history) {
    assert.ok(item.role === 'user' || item.role === 'assistant');
    assert.ok(item.content.length <= 1500);
    assert.deepEqual(Object.keys(item).sort(), ['content', 'role']);
  }
  const totalChars = payload.history.reduce((sum, item) => sum + item.content.length, 0);
  assert.ok(totalChars <= 8000);
});

test('createBackendRequest rejects blank or oversized messages', () => {
  assert.throws(() => createBackendRequest({ message: '   ' }), /enter a message/i);
  assert.throws(
    () => createBackendRequest({ message: 'a'.repeat(1001) }),
    /1000 characters/i
  );
});

test('normalizeBackendResponse maps backend catalogue products, citations, and order links', () => {
  const response = normalizeBackendResponse(
    {
      answer: 'Security deposits are refunded after inspection.',
      grounded: true,
      model: 'qwen3:4b',
      intent: 'product_search',
      status: 'ok',
      sources: [
        { document: 'policy.pdf', page: 2, section: 'Deposits', score: 0.91 },
        { label: 'Blocked external link', href: 'https://example.com' },
      ],
      products: [
        {
          id: '00000000-0000-0000-0000-000000000001',
          name: 'Canon EOS R50',
          slug: 'canon-eos-r50',
          description: 'Compact mirrorless camera.',
          daily_rental_price: '799.50',
          security_deposit: '5000.00',
          category_name: 'Gadgets',
          category_slug: 'gadgets',
          images: [
            { image_url: 'https://cdn.example.com/2.jpg', alt_text: 'Side', display_order: 2, is_primary: false },
            { image_url: 'https://cdn.example.com/1.jpg', alt_text: 'Front', display_order: 1, is_primary: true },
          ],
          attributes: [{ name: 'Mount', value: 'RF' }],
          available_quantity: 4,
        },
      ],
      customer_data: {
        orders: [
          {
            id: 'ord-1',
            order_reference: 'ORD-20261229-AABBCCDD',
            status: 'confirmed',
          },
        ],
      },
    },
    { conversationId: 'client-conversation', hasToken: true }
  );

  assert.equal(response.message, 'Security deposits are refunded after inspection.');
  assert.equal(response.grounded, true);
  assert.equal(response.products.length, 1);
  assert.equal(response.products[0].slug, 'canon-eos-r50');
  assert.equal(response.products[0].dailyPrice, 799.5);
  assert.equal(response.products[0].deposit, 5000);
  assert.equal(response.products[0].primaryImage, 'https://cdn.example.com/1.jpg');
  assert.equal(response.products[0].availableQuantity, 4);
  assert.deepEqual(
    response.sources.map((source) => ({ label: source.label, href: source.href })),
    [
      { label: 'policy.pdf · Page 2 · Deposits', href: null },
      { label: 'Blocked external link', href: null },
      { label: 'Order ORD-20261229-AABBCCDD', href: '/orders/ord-1' },
    ]
  );
});

test('normalizeBackendResponse rejects malformed payloads', () => {
  assert.throws(() => normalizeBackendResponse(null), /invalid response/i);
  assert.throws(() => normalizeBackendResponse({ answer: '   ' }), /empty response/i);
});

function createMemoryStorage(initial = {}) {
  const store = new Map(Object.entries(initial));
  return {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, val) => store.set(key, String(val)),
    removeItem: (key) => store.delete(key),
  };
}

test('readCustomerAccessToken reads only customer token and ignores admin storage', () => {
  const prevLocal = globalThis.localStorage;
  const prevSession = globalThis.sessionStorage;

  try {
    globalThis.localStorage = createMemoryStorage({ leasyt_admin_token: 'admin-jwt' });
    globalThis.sessionStorage = createMemoryStorage({ leasyt_access_token: 'customer-jwt' });
    assert.equal(readCustomerAccessToken(), 'customer-jwt');

    globalThis.sessionStorage = createMemoryStorage();
    assert.equal(readCustomerAccessToken(), null);
  } finally {
    globalThis.localStorage = prevLocal;
    globalThis.sessionStorage = prevSession;
  }
});

test('sendAssistantTurn handles unauthenticated, authenticated 401, and 503 fallback cleanly', async () => {
  const prevFetch = globalThis.fetch;
  const prevLocal = globalThis.localStorage;
  const prevSession = globalThis.sessionStorage;

  try {
    globalThis.localStorage = createMemoryStorage();
    globalThis.sessionStorage = createMemoryStorage();

    // 1. Unauthenticated product search succeeds without Authorization header
    let capturedHeaders = null;
    globalThis.fetch = async (_url, options) => {
      capturedHeaders = options.headers;
      return new Response(
        JSON.stringify({
          answer: 'I found 1 active product.',
          grounded: true,
          sources: [],
          products: [],
          intent: 'product_search',
          status: 'no_results',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    };

    const searchResult = await sendAssistantTurn({
      conversationId: 'c1',
      message: 'Show empty category items',
      history: [],
    });
    assert.equal(capturedHeaders.Authorization, undefined);
    assert.equal(searchResult.status, 'no_results');
    assert.deepEqual(searchResult.products, []);

    // 2. Expired token triggers 401 -> onUnauthorized callback + sign-in link
    globalThis.sessionStorage = createMemoryStorage({ leasyt_access_token: 'expired-jwt' });
    let logoutCalled = false;
    globalThis.fetch = async (_url, options) => {
      capturedHeaders = options.headers;
      return new Response(
        JSON.stringify({ detail: 'Invalid or expired access token.' }),
        { status: 401, headers: { 'Content-Type': 'application/json' } }
      );
    };

    const expiredResult = await sendAssistantTurn(
      { conversationId: 'c2', message: 'Where is my order?', history: [] },
      { onUnauthorized: () => { logoutCalled = true; } }
    );
    assert.equal(capturedHeaders.Authorization, 'Bearer expired-jwt');
    assert.equal(logoutCalled, true);
    assert.equal(expiredResult.requiresAuth, true);
    assert.equal(expiredResult.sources[0].href, '/login');

    // 3. 503 during product search does NOT invent fake catalogue products
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({ detail: 'Service unavailable' }),
        { status: 503, headers: { 'Content-Type': 'application/json' } }
      );

    await assert.rejects(
      () =>
        sendAssistantTurn({
          conversationId: 'c3',
          message: 'Find camera gear for rent',
          history: [],
        }),
      /couldn’t reach the assistant service/i
    );

    // 4. 503 during general FAQ policy query uses Help Centre fallback safely
    const faqFallback = await sendAssistantTurn({
      conversationId: 'c4',
      message: 'What is your cancellation policy?',
      history: [],
    });
    assert.ok(faqFallback.message.length > 0);
    assert.ok(faqFallback.sources.some((source) => source.href === '/faqs'));
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.localStorage = prevLocal;
    globalThis.sessionStorage = prevSession;
  }
});

test('Help Centre fallback refuses personal transaction status questions', () => {
  assert.equal(findHelpCentreFallback('Where is my refund?'), null);
  assert.equal(findHelpCentreFallback('Where are my refunds?'), null);
  assert.equal(findHelpCentreFallback('What is my payment status?'), null);
  assert.equal(findHelpCentreFallback('What is the status of my orders?'), null);
  assert.equal(findHelpCentreFallback('Check my payments'), null);
  assert.equal(findHelpCentreFallback('Has my order been confirmed?'), null);

  assert.ok(findHelpCentreFallback('What is your cancellation policy?'));
  assert.ok(findHelpCentreFallback('Which payment methods are supported?'));
});

test('refund and FAQ intent rules select deposit refund FAQ while preserving existing FAQs', () => {
  const refundCases = [
    'How do refunds work?',
    'How does a refund work?',
    'What is the refund policy?',
    'Are refunds automatic?',
    'Tell me about refunds',
    'When will a deposit be returned?',
    'Is the security deposit refundable?',
    'When will a security deposit be refunded?',
    'How does the security deposit refund work?',
  ];

  for (const question of refundCases) {
    const intent = classifyIntent(question);
    const faq = findRelevantFaq(question, intent);
    assert.equal(
      faq?.id,
      'faq-deposit-refund',
      `Expected "${question}" (intent=${intent}) to map to faq-deposit-refund, got ${faq?.id}`
    );

    const fallback = findHelpCentreFallback(question);
    assert.equal(fallback?.source?.label, 'FAQ · When will a deposit be returned?');
    assert.equal(fallback?.source?.href, '/faqs');
  }

  // Offline prototype FAQ lookup still maps the sample evaluation prompt, while live fallback blocks personal queries.
  assert.equal(
    findRelevantFaq(
      'When will my security deposit be refunded?',
      classifyIntent('When will my security deposit be refunded?')
    )?.id,
    'faq-deposit-refund'
  );
  assert.equal(
    findHelpCentreFallback('When will my security deposit be refunded?'),
    null
  );

  const preservedFaqCases = [
    ['What is your cancellation policy?', 'faq-cancellation'],
    ['How do cancellations work?', 'faq-cancellation'],
    ['How do extensions work?', 'faq-cancellation'],
    ['How do returns work?', 'faq-return'],
    ['What happens if an item is damaged?', 'faq-damage'],
    ['What happens if items get damaged?', 'faq-damage'],
    ['What is the sample security deposit?', 'faq-security-deposit'],
    ['How is the security deposit handled?', 'faq-security-deposit'],
    ['How do security deposits work?', 'faq-security-deposit'],
    ['How does delivery work?', 'faq-delivery'],
  ];

  for (const [question, expectedFaqId] of preservedFaqCases) {
    const intent = classifyIntent(question);
    const faq = findRelevantFaq(question, intent);
    assert.equal(
      faq?.id,
      expectedFaqId,
      `Expected "${question}" (intent=${intent}) to preserve ${expectedFaqId}, got ${faq?.id}`
    );
  }
});

test('natural-language catalogue search prompts classify as recommend_products locally', () => {
  for (const query of [
    'Find books for rent',
    'Browse gadgets for rent',
    'Show all gadgets for rent',
    'Tell me books under 100',
    'Find books under ₹100/day',
    'Show featured rentals',
  ]) {
    assert.equal(
      classifyIntent(query),
      'recommend_products',
      `Expected "${query}" to classify as recommend_products`
    );
  }
});

test('sendAssistantTurn integrates backend search, empty featured results, and refund FAQ fallback safely', async () => {
  const prevFetch = globalThis.fetch;
  const prevLocal = globalThis.localStorage;
  const prevSession = globalThis.sessionStorage;

  try {
    globalThis.localStorage = createMemoryStorage();
    globalThis.sessionStorage = createMemoryStorage();

    // 1. Backend knowledge_query with empty KB (no_evidence) uses refund FAQ fallback
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({
          answer: 'I do not have confirmed information about that.',
          grounded: false,
          sources: [],
          products: [],
          intent: 'knowledge_query',
          status: 'no_evidence',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );

    const refundTurn = await sendAssistantTurn({
      conversationId: 'int-1',
      message: 'How do refunds work?',
      history: [],
    });
    assert.match(refundTurn.message, /no deposit refund or release can occur/i);
    assert.deepEqual(refundTurn.sources, [
      { label: 'FAQ · When will a deposit be returned?', href: '/faqs' },
    ]);

    // 2. Backend product_search returns normalized products
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({
          answer: 'I found 1 active product in our catalogue.',
          grounded: true,
          sources: [],
          products: [
            {
              id: '00000000-0000-0000-0000-000000000010',
              name: 'Clean Code',
              slug: 'clean-code',
              description: 'Software craftsmanship.',
              daily_rental_price: '85.00',
              security_deposit: '300.00',
              category_name: 'Books',
              category_slug: 'books',
              images: [],
              attributes: [],
              available_quantity: 5,
            },
          ],
          intent: 'product_search',
          status: 'ok',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );

    const booksTurn = await sendAssistantTurn({
      conversationId: 'int-2',
      message: 'Find books for rent',
      history: [],
    });
    assert.equal(booksTurn.intent, 'product_search');
    assert.equal(booksTurn.status, 'ok');
    assert.equal(booksTurn.products.length, 1);
    assert.equal(booksTurn.products[0].slug, 'clean-code');
    assert.equal(booksTurn.products[0].dailyPrice, 85);

    // 3. Backend no_results for featured rentals preserves empty product list
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({
          answer: 'There are no featured products marked in our active catalogue right now.',
          grounded: false,
          sources: [],
          products: [],
          intent: 'product_search',
          status: 'no_results',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );

    const featuredTurn = await sendAssistantTurn({
      conversationId: 'int-3',
      message: 'Show featured rentals',
      history: [],
    });
    assert.equal(featuredTurn.status, 'no_results');
    assert.deepEqual(featuredTurn.products, []);

    // 4. 503 during plural personal status query must NOT use FAQ fallback
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({ detail: 'Service unavailable' }),
        { status: 503, headers: { 'Content-Type': 'application/json' } }
      );

    await assert.rejects(
      () =>
        sendAssistantTurn({
          conversationId: 'int-4',
          message: 'Where are my refunds?',
          history: [],
        }),
      /couldn’t reach the assistant service/i
    );
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.localStorage = prevLocal;
    globalThis.sessionStorage = prevSession;
  }
});

test('distinguishes generic deposit and refund policy from personal status queries', () => {
  const genericPolicyQueries = [
    'How do refunds work?',
    'How does the security deposit refund work?',
    'When is a security deposit refunded?',
    'What does the sample security deposit mean?',
    'How is the security deposit handled?',
  ];
  for (const query of genericPolicyQueries) {
    assert.equal(
      isPersonalTransactionStatusQuery(query),
      false,
      `Expected generic query "${query}" not to be treated as personal status`
    );
    assert.ok(
      findHelpCentreFallback(query),
      `Expected generic query "${query}" to resolve to Help Centre FAQ`
    );
  }

  const personalStatusQueries = [
    'Where is my security deposit?',
    'Has my security deposit been refunded?',
    'When will I get my security deposit back?',
    'When will my security deposit be refunded?',
    'Was my cancellation approved?',
    'Is my cancellation pending?',
    'Has my order been cancelled?',
    'Check payment for order ORD-20261226-AAA11101',
    'Has my refund been credited?',
  ];
  for (const query of personalStatusQueries) {
    assert.equal(
      isPersonalTransactionStatusQuery(query),
      true,
      `Expected personal query "${query}" to be flagged as personal status`
    );
    assert.equal(
      findHelpCentreFallback(query),
      null,
      `Personal query "${query}" must never fall back to generic Help Centre FAQs`
    );
  }
});

test('network failure triggers FAQ fallback while programming bugs and malformed responses do not', async () => {
  const prevFetch = globalThis.fetch;
  const prevLocal = globalThis.localStorage;
  const prevSession = globalThis.sessionStorage;

  try {
    globalThis.localStorage = createMemoryStorage();
    globalThis.sessionStorage = createMemoryStorage();

    // 1. Genuine network error (TypeError from fetch) -> Help Centre FAQ fallback on general policy
    globalThis.fetch = async () => {
      throw new TypeError('Failed to fetch');
    };
    const offlineFaq = await sendAssistantTurn({
      conversationId: 'net-1',
      message: 'What is your cancellation policy?',
      history: [],
    });
    assert.ok(offlineFaq.sources.some((source) => source.href === '/faqs'));

    // 2. Malformed HTTP 200 JSON payload -> explicit error, NOT disguised as FAQ or network outage
    globalThis.fetch = async () =>
      new Response('not-valid-json', {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    await assert.rejects(
      () =>
        sendAssistantTurn({
          conversationId: 'mal-1',
          message: 'What is your cancellation policy?',
          history: [],
        }),
      /invalid response/i
    );

    // 3. Empty answer in HTTP 200 response -> explicit error, NOT FAQ fallback
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ answer: '   ' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    await assert.rejects(
      () =>
        sendAssistantTurn({
          conversationId: 'mal-2',
          message: 'What is your cancellation policy?',
          history: [],
        }),
      /empty response/i
    );

    // 4. HTTP 500 unexpected server error -> NOT disguised as FAQ fallback
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: 'Internal server error' }), {
        status: 500,
        headers: { 'Content-Type': 'application/json' },
      });
    await assert.rejects(
      () =>
        sendAssistantTurn({
          conversationId: 'srv-500',
          message: 'What is your cancellation policy?',
          history: [],
        }),
      /unexpected server error/i
    );
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.localStorage = prevLocal;
    globalThis.sessionStorage = prevSession;
  }
});

test('HTTP 401 vs 403 inactive vs 403 forbidden and cart deposit wording behave accurately', async () => {
  const prevFetch = globalThis.fetch;
  const prevLocal = globalThis.localStorage;
  const prevSession = globalThis.sessionStorage;

  try {
    globalThis.localStorage = createMemoryStorage();
    globalThis.sessionStorage = createMemoryStorage({ leasyt_access_token: 'active-jwt' });

    // 1. 403 "User account is inactive." clears unusable session without claiming session expiration
    let unauthorizedCalls = 0;
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: 'User account is inactive.' }), {
        status: 403,
        headers: { 'Content-Type': 'application/json' },
      });

    const inactiveTurn = await sendAssistantTurn(
      { conversationId: 'f403-1', message: 'Where is my security deposit?', history: [] },
      { onUnauthorized: () => { unauthorizedCalls += 1; } }
    );
    assert.equal(unauthorizedCalls, 1);
    assert.equal(inactiveTurn.requiresAuth, false);
    assert.match(inactiveTurn.message, /currently inactive/i);
    assert.doesNotMatch(inactiveTurn.message, /expired/i);
    assert.equal(inactiveTurn.sources[0]?.href, '/contact');

    // 2. Non-inactive 403 does NOT call onUnauthorized / log out the user
    unauthorizedCalls = 0;
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: 'You do not have permission for this item.' }), {
        status: 403,
        headers: { 'Content-Type': 'application/json' },
      });

    const forbiddenTurn = await sendAssistantTurn(
      { conversationId: 'f403-2', message: 'Show my cart summary', history: [] },
      { onUnauthorized: () => { unauthorizedCalls += 1; } }
    );
    assert.equal(unauthorizedCalls, 0);
    assert.equal(forbiddenTurn.intent, 'authorization_error');
    assert.equal(forbiddenTurn.status, 'forbidden');
    assert.match(forbiddenTurn.message, /do not have permission/i);

    // 3. Live cart summary distinguishes listed security deposit estimate from collected funds
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({
          item_count: 1,
          items: [{ product: { name: 'Sony Camera' }, quantity: 1, rental_duration_days: 3 }],
          rental_subtotal: '900.00',
          security_deposit_total: '3000.00',
          estimated_total: '3900.00',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );

    const cartTurn = await sendAssistantTurn({
      conversationId: 'cart-1',
      message: 'What is in my cart?',
      history: [],
    });
    assert.equal(cartTurn.intent, 'cart_summary');
    assert.match(cartTurn.message, /listed security deposit estimate/i);
    assert.match(cartTurn.message, /does not collect a deposit/i);
    assert.doesNotMatch(cartTurn.message, /refundable security deposit/i);
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.localStorage = prevLocal;
    globalThis.sessionStorage = prevSession;
  }
});

test('contextual product recommendation failures fall back cleanly to /assistant/turn', async () => {
  const prevFetch = globalThis.fetch;
  const prevLocal = globalThis.localStorage;
  const prevSession = globalThis.sessionStorage;

  try {
    globalThis.localStorage = createMemoryStorage();
    globalThis.sessionStorage = createMemoryStorage();

    const calledUrls = [];
    globalThis.fetch = async (url) => {
      calledUrls.push(String(url));
      if (String(url).includes('/recommendations')) {
        return new Response(JSON.stringify({ detail: 'Recommendation error' }), {
          status: 503,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (String(url).includes('/products/canon-eos-r50')) {
        return new Response(
          JSON.stringify({ id: 'prod-1', name: 'Canon EOS R50', slug: 'canon-eos-r50' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response(
        JSON.stringify({
          answer: 'Fallback assistant search found active camera gear.',
          grounded: true,
          sources: [],
          products: [],
          intent: 'product_recommendation',
          status: 'ok',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    };

    const result = await sendAssistantTurn({
      conversationId: 'rec-fallback',
      message: 'Show similar options',
      history: [],
      context: { currentProductSlug: 'canon-eos-r50' },
    });

    assert.ok(calledUrls.some((u) => u.endsWith('/products/canon-eos-r50')));
    assert.ok(calledUrls.some((u) => u.includes('/recommendations')));
    assert.ok(calledUrls.some((u) => u.endsWith('/assistant/turn')));
    assert.match(result.message, /fallback assistant search/i);
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.localStorage = prevLocal;
    globalThis.sessionStorage = prevSession;
  }
});

test('product card validation and normalizeProduct reject invalid prices, deposits, stock, and unsafe image URLs', () => {
  assert.equal(
    parseProductCardData({ name: '  ', dailyPrice: 100 }),
    null
  );
  assert.equal(
    parseProductCardData({ name: 'Camera', dailyPrice: -10 }),
    null
  );
  assert.equal(
    parseProductCardData({ name: 'Camera', dailyPrice: Number.NaN }),
    null
  );
  assert.equal(
    parseProductCardData({ name: 'Camera', dailyPrice: 'Infinity' }),
    null
  );
  assert.equal(
    parseProductCardData({ name: 'Camera', dailyPrice: 100, deposit: -50 }),
    null
  );
  assert.equal(
    parseProductCardData({ name: 'Camera', dailyPrice: 100, availableQuantity: -1 }),
    null
  );
  assert.equal(
    parseProductCardData({ name: 'Camera', dailyPrice: 100, availableQuantity: 2.5 }),
    null
  );

  const validCard = parseProductCardData({
    name: 'Canon Camera',
    slug: 'canon-camera',
    daily_rental_price: '0',
    images: [
      { image_url: 'javascript:alert(1)', is_primary: true },
      { image_url: '//evil.example/img.png', display_order: 0 },
      { image_url: 'https://cdn.example.com/safe.jpg', display_order: 1 },
    ],
  });
  assert.equal(validCard?.dailyPrice, 0);
  assert.equal(validCard?.deposit, null);
  assert.equal(validCard?.imageUrl, 'https://cdn.example.com/safe.jpg');

  const normalized = normalizeBackendResponse({
    answer: 'Here is a clean product.',
    products: [
      { id: 'bad-1', name: 'Negative Item', slug: 'bad-1', daily_rental_price: '-5.00' },
      {
        id: 'good-1',
        name: 'Atomic Habits',
        slug: 'atomic-habits',
        daily_rental_price: '35.00',
        available_quantity: 0,
        images: [{ image_url: 'javascript:alert(1)' }],
      },
    ],
  });
  assert.equal(normalized.products.length, 1);
  assert.equal(normalized.products[0].slug, 'atomic-habits');
  assert.equal(normalized.products[0].deposit, null);
  assert.equal(normalized.products[0].primaryImage, null);
  assert.equal(normalized.products[0].availableQuantity, 0);
});

test('auth storage helpers survive blocked storage getters and handle fallbacks safely', () => {
  const prevLocalDesc = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  const prevSessionDesc = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage');

  try {
    Object.defineProperty(globalThis, 'localStorage', {
      configurable: true,
      get() {
        throw new Error('SecurityError: storage disabled');
      },
    });
    Object.defineProperty(globalThis, 'sessionStorage', {
      configurable: true,
      value: createMemoryStorage({ leasyt_access_token: 'fallback-token' }),
    });

    assert.equal(readStoredAuthToken(), 'fallback-token');
    assert.equal(readCustomerAccessToken(), 'fallback-token');
    assert.equal(saveStoredAuthToken('new-token', true), true);
    assert.equal(readStoredAuthToken(), 'new-token');
    assert.equal(saveStoredAuthToken('session-token', false), true);
    assert.equal(readStoredAuthToken(), 'session-token');
    assert.doesNotThrow(() => clearStoredAuthToken());
    assert.equal(readStoredAuthToken(), null);

    Object.defineProperty(globalThis, 'sessionStorage', {
      configurable: true,
      get() {
        throw new Error('SecurityError: sessionStorage disabled');
      },
    });
    assert.equal(readStoredAuthToken(), null);
    assert.equal(readCustomerAccessToken(), null);
    assert.equal(saveStoredAuthToken('blocked-token', true), false);
    assert.doesNotThrow(() => clearStoredAuthToken());
  } finally {
    if (prevLocalDesc) {
      Object.defineProperty(globalThis, 'localStorage', prevLocalDesc);
    } else {
      delete globalThis.localStorage;
    }
    if (prevSessionDesc) {
      Object.defineProperty(globalThis, 'sessionStorage', prevSessionDesc);
    } else {
      delete globalThis.sessionStorage;
    }
  }
});

test('assistant coordinator queues auth-loading messages, prevents duplicates, and drops stale responses', async () => {
  // 1. Auth-loading capture + flush + duplicate suppression
  const calls = [];
  const coordinator = createAssistantCoordinator({
    pacingDelayMs: 0,
    sendTurn: async (req) => {
      calls.push(req);
      return {
        conversationId: req.conversationId,
        message: `Reply for ${req.message}`,
        intent: 'customer_order_query',
        status: 'ok',
        grounded: true,
        products: [],
        sources: [],
        suggestedPrompts: [],
      };
    },
  });

  coordinator.handleAuthChange({ authLoading: true, userId: null });
  const acceptedQueued = coordinator.sendMessage('Show my recent orders', { route: '/' });
  const duplicateDuringPending = coordinator.sendMessage('Second click ignored', { route: '/' });
  assert.equal(acceptedQueued, true);
  assert.equal(duplicateDuringPending, false);
  assert.equal(coordinator.getState().isResponding, true);
  assert.equal(calls.length, 0);

  coordinator.handleAuthChange({ authLoading: false, userId: 'user-1' });
  await new Promise((resolve) => setTimeout(resolve, 10));

  assert.equal(calls.length, 1);
  assert.equal(calls[0].message, 'Show my recent orders');
  assert.equal(coordinator.getState().isResponding, false);
  assert.ok(
    coordinator.getState().messages.some((m) => m.role === 'user' && m.content === 'Show my recent orders')
  );
  assert.ok(
    coordinator.getState().messages.some((m) => m.role === 'assistant' && m.content === 'Reply for Show my recent orders')
  );

  // 2. dispose() aborts in-flight response and resets isResponding without stale mutation (StrictMode safe)
  let deferredResolve;
  const staleCoordinator = createAssistantCoordinator({
    pacingDelayMs: 0,
    sendTurn: () =>
      new Promise((resolve) => {
        deferredResolve = resolve;
      }),
  });
  staleCoordinator.handleAuthChange({ authLoading: false, userId: 'user-2' });
  staleCoordinator.sendMessage('Slow request', { route: '/' });
  assert.equal(staleCoordinator.getState().isResponding, true);

  staleCoordinator.dispose();
  assert.equal(staleCoordinator.getState().isResponding, false);
  const messageCountBeforeStale = staleCoordinator.getState().messages.length;

  deferredResolve({
    conversationId: 'conv-stale',
    message: 'Stale reply that must be ignored',
    intent: 'product_search',
    status: 'ok',
    grounded: false,
    products: [],
    sources: [],
    suggestedPrompts: [],
  });
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(staleCoordinator.getState().messages.length, messageCountBeforeStale);

  // 3. 401 unauthorized callback scrubs prior private turns while preserving current prompt + auth reply
  let loggedOut = false;
  let unauthCoordinator;
  let turnIndex = 0;
  unauthCoordinator = createAssistantCoordinator({
    pacingDelayMs: 0,
    onLogout: () => {
      loggedOut = true;
      unauthCoordinator.handleAuthChange({ authLoading: false, userId: null });
    },
    sendTurn: async (req, { onUnauthorized }) => {
      turnIndex += 1;
      if (turnIndex === 1) {
        return {
          conversationId: req.conversationId,
          message: 'Private order ORD-20261229-SECRET99 is confirmed.',
          intent: 'customer_order_query',
          status: 'ok',
          grounded: true,
          products: [],
          sources: [],
          suggestedPrompts: [],
        };
      }
      onUnauthorized();
      return {
        conversationId: 'c-auth',
        message: 'Your customer session expired or is no longer valid.',
        intent: 'auth_required',
        status: 'clarification',
        grounded: false,
        products: [],
        sources: [{ label: 'Sign in to LEASYT', href: '/login' }],
        suggestedPrompts: [],
        requiresAuth: true,
      };
    },
  });
  unauthCoordinator.handleAuthChange({ authLoading: false, userId: 'user-1' });
  unauthCoordinator.sendMessage('Show my recent orders', { route: '/' });
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(unauthCoordinator.getState().messages.length, 3);

  unauthCoordinator.sendMessage('Check my refund', { route: '/' });
  await new Promise((resolve) => setTimeout(resolve, 10));

  const postAuthMessages = unauthCoordinator.getState().messages;
  assert.equal(loggedOut, true);
  assert.equal(postAuthMessages.length, 3);
  assert.ok(!postAuthMessages.some((m) => /ORD-20261229-SECRET99/.test(m.content)));
  assert.equal(postAuthMessages[1].content, 'Check my refund');
  assert.equal(postAuthMessages[2].requiresAuth, true);
});
