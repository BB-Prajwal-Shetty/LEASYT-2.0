import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { answerWithLocalKnowledge } from './localAgent.js';
import { normalizeBackendResponse } from './assistantService.js';
import { PRODUCTS } from '../data/categoryData.js';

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

test('backend adapter accepts only known products and internal source links', () => {
  const response = normalizeBackendResponse(
    {
      conversationId: 'server-conversation',
      message: 'A grounded reply.',
      productIds: ['book-1', 'untrusted-product'],
      sources: [
        { label: 'Product details', href: '/products/book-1' },
        { label: 'External redirect', href: 'https://example.com' },
      ],
      suggestedPrompts: ['Next question'],
    },
    { conversationId: 'client-conversation' }
  );

  assert.equal(response.conversationId, 'server-conversation');
  assert.deepEqual(response.productIds, ['book-1']);
  assert.deepEqual(
    response.sources.map((source) => source.href),
    ['/products/book-1', null]
  );
});
