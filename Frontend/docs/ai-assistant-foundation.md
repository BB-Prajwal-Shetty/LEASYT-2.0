# LEASYT assistant foundation

## What runs today

Jinjurli is LEASYT’s original, locally illustrated silver-and-teal robotic puppy mascot and smart rental companion. The assistant is a deterministic frontend prototype, not a connected LLM or a trained model. When `VITE_ASSISTANT_API_URL` is unset, the interface calls the local knowledge layer only.

The local assistant uses:

- `src/data/categoryData.js` as the sole source for the 100 sample products, category labels, daily rates, images, and category-level sample deposits.
- `src/utils/catalog.js` for catalogue search.
- `src/utils/cart.js` for rental estimates, inclusive days, cart totals, and explicit add-to-cart actions.
- `src/data/helpContent.js` for the shared Help Centre and FAQ knowledge.
- `src/assistant/intents.js` for transparent intent rules.
- `src/assistant/knowledge.js` for catalogue and FAQ retrieval.
- `src/assistant/localAgent.js` for answer composition and response metadata.
- `src/assistant/assistantService.js` for local execution or the optional backend adapter.
- `src/assistant/AssistantContext.jsx` for in-memory conversation state, retry, clear, and UI lifecycle.

Conversation messages remain in React memory and are cleared on refresh. The local mode sends no assistant messages or cart context to a server. A recommendation card can add one unit for one day starting today only after the customer explicitly selects that action; different dates and durations remain available on the product page.

## Knowledge coverage and known gaps

The canonical product records currently contain only an ID, name, category, category label, daily price, and image. They do not provide verified product descriptions, condition, size, specifications, popularity, ratings, or availability. The assistant therefore compares only listed names, categories, and sample rates; it does not invent other product facts.

The shared FAQ set documents current prototype behavior. It is not a complete set of approved live-service policies. Business decisions still needed include inventory and serviceability, delivery areas and timing, customer eligibility, rental extensions, cancellation cutoffs, return and inspection rules, damage assessment, deposit collection/release, refunds, support escalation, and retention/deletion rules for a production service.

## Training decision

No model training or fine-tuning is justified yet. The repository has no consented and curated conversation examples, annotated intent/outcome labels, approved live-business policies, independent held-out evaluation set, selected model/training environment, or measured baseline that training could improve. The existing catalogue and FAQs are useful retrieval sources, but not a representative training corpus. Fine-tuning now would risk memorizing prototype wording and unsupported assumptions.

`src/data/assistant-evaluation.json` is a small, versioned **evaluation-only** fixture. It is not training data. Run it with `npm run test:assistant`. It checks representative intents, catalogue IDs and rates, inclusive rental arithmetic, cart totals, support answers, and important non-claims.

Before any customization or fine-tuning:

1. Approve authoritative product and operational knowledge, with owners, effective dates, and source references.
2. Define intent labels, escalation behavior, what must be asked before a cart action, and a policy for uncertainty and unsupported claims.
3. Collect reviewed, consented, de-identified examples; exclude credentials, payment data, identity documents, and unnecessary personal data.
4. Version a dataset with fields such as `id`, `locale`, `input`, `intent`, `context`, `sourceIds`, `expectedFacts`, `expectedProductIds`, `forbiddenClaims`, and reviewer/version metadata. Keep training, development, and held-out test sets separate by conversation.
5. Establish a retrieval-first baseline and compare it with any proposed model using intent macro-F1, retrieval recall@k, answer correctness/grounding, unsupported-claim rate, policy compliance, task success, and latency.
6. Select a model, hosting and privacy approach only after benchmarking representative evaluations and estimating inference/training costs. Fine-tune only if a measured behavior gap cannot be solved more simply with better source data, retrieval, or structured tools.

## Future FastAPI contract

Set `VITE_ASSISTANT_API_URL` to a trusted API base URL to enable the adapter. Do not put provider credentials, model keys, or secrets in Vite environment variables or browser code. The current frontend expects:

```http
POST {VITE_ASSISTANT_API_URL}/v1/assistant/turn
Content-Type: application/json
```

Request:

```json
{
  "schemaVersion": 1,
  "conversationId": "client-generated-id",
  "message": "How much is Atomic Habits for 3 days?",
  "history": [{"role": "user", "content": "Show books"}],
  "context": {
    "locale": "en-IN",
    "currentProductId": null,
    "route": "/",
    "cartItems": []
  }
}
```

Expected response:

```json
{
  "conversationId": "client-or-server-id",
  "message": "Grounded answer text",
  "intent": "pricing",
  "productIds": ["book-1"],
  "estimateDays": 3,
  "allowAddToCart": false,
  "sources": [{"label": "Sample catalogue", "href": "/products/book-1"}],
  "suggestedPrompts": ["Explain the sample deposit"]
}
```

The client filters product IDs against its canonical catalogue, limits message/history sizes, and permits only internal source links. API/network/shape failures are surfaced in the chat with retry; they do not silently fall back to a success-shaped local answer. A future backend should own provider secrets, authorization, persistent memory, source permissions, structured rental/cart tools, rate limits, privacy controls, and evaluation/observability.

## Extension points

- Replace keyword retrieval in `knowledge.js` with hybrid lexical/vector retrieval over versioned product and policy documents, retaining source IDs and freshness metadata.
- Keep tool schemas separate from generated text. Tools that mutate a cart should validate canonical product IDs, dates, duration, and quantities and should require explicit customer confirmation.
- Add customer/order context only when authorized and necessary; do not infer availability, delivery, or account facts from browser state.
- Keep deterministic checks for price, inclusive duration, deposits, cart totals, and policy limitations even if a future model generates natural-language responses.
