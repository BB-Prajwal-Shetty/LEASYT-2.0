"""Unit tests for the Jinjurli deterministic customer intent classifier."""

from typing import Any

import pytest

from app.services.ai.intent_classifier import (
    AssistantIntent,
    IntentClassifier,
    classify_intent,
)


def test_assistant_intent_enum_members_and_string_values() -> None:
    expected = {
        AssistantIntent.KNOWLEDGE_QUERY: "knowledge_query",
        AssistantIntent.PRODUCT_SEARCH: "product_search",
        AssistantIntent.PRODUCT_DETAILS: "product_details",
        AssistantIntent.PRODUCT_RECOMMENDATION: "product_recommendation",
        AssistantIntent.PRODUCT_COMPARISON: "product_comparison",
        AssistantIntent.CUSTOMER_ORDER_QUERY: "customer_order_query",
        AssistantIntent.PAYMENT_STATUS: "payment_status",
        AssistantIntent.REFUND_STATUS: "refund_status",
        AssistantIntent.CUSTOMER_REQUEST_STATUS: "customer_request_status",
        AssistantIntent.UNKNOWN: "unknown",
    }

    assert set(AssistantIntent) == set(expected.keys())
    for member, value in expected.items():
        assert isinstance(member, str)
        assert member == value


@pytest.mark.parametrize(
    ("invalid_limit",),
    [
        (True,),
        (False,),
        (0.5,),
        (10.5,),
        ("100",),
        (0,),
        (-1,),
        (-100,),
    ],
)
def test_constructor_rejects_invalid_max_message_length(invalid_limit: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        IntentClassifier(max_message_length=invalid_limit)


@pytest.mark.parametrize(
    "message",
    [
        "What is your cancellation policy?",
        "How does the security deposit refund work?",
        "Do you deliver to Indiranagar and what is the delivery fee?",
        "What is the minimum and maximum rental duration?",
        "Tell me about your late return policy",
        "Do you have free delivery?",
        "What KYC or ID proof is required to rent?",
        "How does LEASYT work?",
        "How is the security deposit handled?",
        "How do refunds work?",
        "What is the rental duration limit?",
    ],
)
def test_classifies_knowledge_queries(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.KNOWLEDGE_QUERY
    assert classifier.classify_intent(message) is AssistantIntent.KNOWLEDGE_QUERY
    assert classify_intent(message) is AssistantIntent.KNOWLEDGE_QUERY


@pytest.mark.parametrize(
    "message",
    [
        "Show me DSLR cameras for rent",
        "Do you have bridal jewellery?",
        "Search for Python programming books",
        "List all silk lehengas",
        "I want to rent a royal sherwani",
        "Costumes available to rent",
        "Looking for mirrorless cameras",
        "Find books for rent",
        "Browse gadgets for rent",
        "Show all gadgets for rent",
        "Tell me books under 100",
        "Tell me which books are under 100",
        "Find books under ₹100/day",
        "Show featured rentals",
    ],
)
def test_classifies_product_searches(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.PRODUCT_SEARCH


@pytest.mark.parametrize(
    "message",
    [
        "What is the daily rental price of the Sony Alpha?",
        "What is the security deposit for the Royal Sherwani?",
        "Is the Temple Necklace available?",
        "How many Sony microphones are in stock?",
        "Tell me more about the Silk Lehenga",
        "What material is the Kundan Choker?",
        "Check availability of Canon EOS R50",
        "Does the Sony Alpha come with a lens?",
    ],
)
def test_classifies_product_details(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.PRODUCT_DETAILS


@pytest.mark.parametrize(
    "message",
    [
        "Can you recommend a camera for a wedding?",
        "Suggest some jewellery for a reception",
        "What should I rent for a Diwali party?",
        "Help me choose a costume for a photoshoot",
        "What are the best gadgets to rent for travel?",
        "Show me your top picks for wedding outfits",
        "I am looking for a camera, what do you recommend?",
    ],
)
def test_classifies_product_recommendations(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.PRODUCT_RECOMMENDATION


@pytest.mark.parametrize(
    "message",
    [
        "Compare Canon EOS R50 and Sony ZV-E10",
        "Canon EOS R50 vs Sony ZV-E10",
        "What is the difference between Royal Sherwani and Velvet Bandhgala?",
        "Which is better, Gold Necklace or Kundan Choker?",
        "How does the Sony Alpha compare to the Nikon Z30?",
    ],
)
def test_classifies_product_comparisons(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.PRODUCT_COMPARISON


@pytest.mark.parametrize(
    "invalid_input",
    [
        None,
        "",
        "   ",
        "\n\t  ",
        123,
        45.67,
        True,
        ["show me cameras"],
        {"message": "show me cameras"},
        "???",
        "12345",
        "price",
        "compare",
        "recommend",
        "books",
    ],
)
def test_empty_invalid_single_word_and_non_string_inputs_return_unknown(
    invalid_input: Any,
) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(invalid_input) is AssistantIntent.UNKNOWN
    assert classifier.classify_intent(invalid_input) is AssistantIntent.UNKNOWN
    assert classify_intent(invalid_input) is AssistantIntent.UNKNOWN


@pytest.mark.parametrize(
    "message",
    [
        "hi",
        "Hello",
        "Hey Jinjurli!",
        "Good morning",
        "Thank you",
        "Who are you?",
        "What is the weather in Bengaluru?",
        "Write a Python sorting function",
    ],
)
def test_greetings_and_off_topic_messages_return_unknown(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.UNKNOWN


@pytest.mark.parametrize(
    "message",
    [
        "show me something",
        "tell me about it",
        "find something",
        "is it available?",
        "what is the price of that?",
        "compare them",
        "check availability",
        "help me",
    ],
)
def test_vague_requests_return_unknown(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.UNKNOWN


@pytest.mark.parametrize(
    "message",
    [
        "Search for cameras and explain your cancellation policy",
        "What is the price of Sony A7 and what is your refund policy?",
        "Compare Canon vs Sony and explain your late fee policy",
        "Recommend a sherwani and explain your KYC process",
        "What is the price of Sony A7 and compare Canon R50 vs Nikon Z30?",
        "List all gadgets and compare Canon vs Nikon",
    ],
)
def test_ambiguous_or_overlapping_intents_return_unknown(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.UNKNOWN


def test_messages_exceeding_configured_length_return_unknown() -> None:
    short_classifier = IntentClassifier(max_message_length=50)

    within_limit = "What is your cancellation policy?"
    assert len(within_limit) <= 50
    assert short_classifier.classify(within_limit) is AssistantIntent.KNOWLEDGE_QUERY

    over_limit = "Show me DSLR cameras for rent " + ("x" * 30)
    assert len(over_limit) > 50
    assert short_classifier.classify(over_limit) is AssistantIntent.UNKNOWN

    huge_input = "Show me cameras " + ("a" * 500)
    assert short_classifier.classify(huge_input) is AssistantIntent.UNKNOWN

    default_classifier = IntentClassifier()
    default_over_limit = "Search for cameras " + ("x" * IntentClassifier.DEFAULT_MAX_MESSAGE_LENGTH)
    assert default_classifier.classify(default_over_limit) is AssistantIntent.UNKNOWN


def test_whitespace_normalization_and_determinism() -> None:
    classifier = IntentClassifier()
    messy_message = "   COMPARE   Canon   EOS   R50   and   Sony   ZV-E10   "

    first = classifier.classify(messy_message)
    second = classifier.classify(messy_message)

    assert first is AssistantIntent.PRODUCT_COMPARISON
    assert second is AssistantIntent.PRODUCT_COMPARISON


@pytest.mark.parametrize(
    "message",
    [
        "My orders.",
        "My recent orders.",
        "My order details.",
        "My order status.",
        "Tracking my order.",
        "Where is my order?",
        "Has my order been delivered?",
        "Show me my recent orders.",
        "Check my order status.",
        "What is the status of my order?",
        "When will my order be delivered?",
        "Do I have any active orders?",
        "Tell me the status of my order.",
        "Tell me my recent orders.",
    ],
)
def test_classifies_customer_order_queries(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.CUSTOMER_ORDER_QUERY
    assert classifier.classify_intent(message) is AssistantIntent.CUSTOMER_ORDER_QUERY
    assert classify_intent(message) is AssistantIntent.CUSTOMER_ORDER_QUERY


@pytest.mark.parametrize(
    "message",
    [
        "Did my payment succeed?",
        "Is my payment confirmed?",
        "What is my payment status?",
        "Was my order payment completed?",
        "My payment is pending.",
        "Has my payment gone through?",
        "Check my deposit payment status.",
        "Why is my payment still pending?",
        "Has my security deposit payment been received?",
        "Tell me the status of my payment.",
    ],
)
def test_classifies_payment_status_queries(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.PAYMENT_STATUS
    assert classifier.classify_intent(message) is AssistantIntent.PAYMENT_STATUS
    assert classify_intent(message) is AssistantIntent.PAYMENT_STATUS


@pytest.mark.parametrize(
    "message",
    [
        "Where is my refund?",
        "What is my refund status?",
        "Has my refund been processed?",
        "Is my refund completed?",
        "My refund is still pending.",
        "Is my security deposit refund credited?",
        "When will I receive my refund?",
        "Check my refund status.",
        "Did I receive my refund yet?",
        "What happened to my refund?",
        "Tell me the status of my refund.",
    ],
)
def test_classifies_refund_status_queries(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.REFUND_STATUS
    assert classifier.classify_intent(message) is AssistantIntent.REFUND_STATUS
    assert classify_intent(message) is AssistantIntent.REFUND_STATUS


@pytest.mark.parametrize(
    "message",
    [
        "What is the status of my cancellation request?",
        "Has my return request been approved?",
        "Is my rental extension request pending?",
        "What happened to my submitted request?",
        "Check my cancellation request status.",
        "Has my tenure extension request been approved?",
        "Any update on my return request?",
        "What is my return request status?",
        "My extension request is still pending.",
        "Tell me the status of my cancellation request.",
    ],
)
def test_classifies_customer_request_status_queries(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.CUSTOMER_REQUEST_STATUS
    assert classifier.classify_intent(message) is AssistantIntent.CUSTOMER_REQUEST_STATUS
    assert classify_intent(message) is AssistantIntent.CUSTOMER_REQUEST_STATUS


@pytest.mark.parametrize(
    "message",
    [
        "order",
        "my order",
        "order status",
        "status",
        "payment",
        "payment status",
        "refund",
        "refund status",
        "request",
        "my request",
        "cancel",
        "return",
        "I want a refund",
        "my cancellation request",
    ],
)
def test_generic_and_vague_customer_messages_return_unknown(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.UNKNOWN
    assert classifier.classify_intent(message) is AssistantIntent.UNKNOWN
    assert classify_intent(message) is AssistantIntent.UNKNOWN


@pytest.mark.parametrize(
    "message",
    [
        "How do I cancel my order?",
        "How can I request a refund?",
        "How do I return a rental?",
        "How do I track my order?",
        "How can I extend my rental?",
        "How do I make a payment?",
        "Can I cancel my order?",
        "Can I extend my rental?",
        "What is your cancellation policy?",
        "What is your return policy?",
        "How do refunds work?",
        "What payment methods do you accept?",
    ],
)
def test_howto_and_policy_questions_remain_knowledge_query(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.KNOWLEDGE_QUERY
    assert classifier.classify_intent(message) is AssistantIntent.KNOWLEDGE_QUERY
    assert classify_intent(message) is AssistantIntent.KNOWLEDGE_QUERY


@pytest.mark.parametrize(
    "message",
    [
        "Where is my order and what is my refund status?",
        "Did my payment succeed and has my order been delivered?",
        "What is my refund status and has my return request been approved?",
        "Check my payment and refund status.",
        "Check my order and payment status.",
        "What is your refund policy and has my refund been processed?",
        "How do I cancel my order and what is my payment status?",
        "Show me washing machines for rent and where is my order?",
        "Compare Bosch vs LG washing machine and recommend a fridge.",
    ],
)
def test_multiple_distinct_intents_return_unknown(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.UNKNOWN
    assert classifier.classify_intent(message) is AssistantIntent.UNKNOWN
    assert classify_intent(message) is AssistantIntent.UNKNOWN


@pytest.mark.parametrize(
    ("raw_message", "expected_intent"),
    [
        ("  SHOW   me\tmy   recent\n orders.  ", AssistantIntent.CUSTOMER_ORDER_QUERY),
        ("  WAS   my   order\n payment   completed? ", AssistantIntent.PAYMENT_STATUS),
        ("\tHAS  my\n refund   been   processed? ", AssistantIntent.REFUND_STATUS),
        (
            "  What  is   the\tstatus  of  my\ncancellation   request?  ",
            AssistantIntent.CUSTOMER_REQUEST_STATUS,
        ),
        (
            "  Is  my\trental\n  extension   request   pending?  ",
            AssistantIntent.CUSTOMER_REQUEST_STATUS,
        ),
        ("  HOW  do\t I   return\na  rental? ", AssistantIntent.KNOWLEDGE_QUERY),
    ],
)
def test_whitespace_normalization_and_determinism_for_new_intents(
    raw_message: str, expected_intent: AssistantIntent
) -> None:
    classifier = IntentClassifier()
    results_classify = [classifier.classify(raw_message) for _ in range(3)]
    results_classify_intent = [classifier.classify_intent(raw_message) for _ in range(3)]

    assert all(result is expected_intent for result in results_classify)
    assert all(result is expected_intent for result in results_classify_intent)
    assert classify_intent(raw_message) is expected_intent


@pytest.mark.parametrize(
    ("message", "expected_intent"),
    [
        # Generic refund and security-deposit policy questions -> KNOWLEDGE_QUERY
        ("How do refunds work?", AssistantIntent.KNOWLEDGE_QUERY),
        ("How does the security deposit refund work?", AssistantIntent.KNOWLEDGE_QUERY),
        ("When is a security deposit refunded?", AssistantIntent.KNOWLEDGE_QUERY),
        ("How is a security deposit handled?", AssistantIntent.KNOWLEDGE_QUERY),
        ("What does the sample security deposit mean?", AssistantIntent.KNOWLEDGE_QUERY),
        ("How do I get my deposit back?", AssistantIntent.KNOWLEDGE_QUERY),
        # Personal security-deposit and refund status questions -> REFUND_STATUS
        ("Where is my security deposit?", AssistantIntent.REFUND_STATUS),
        ("Has my security deposit been refunded?", AssistantIntent.REFUND_STATUS),
        ("When will I get my security deposit back?", AssistantIntent.REFUND_STATUS),
        ("When will my security deposit be refunded?", AssistantIntent.REFUND_STATUS),
        ("My security deposit is still not refunded", AssistantIntent.REFUND_STATUS),
        (
            "Check security deposit refund for order ORD-20261226-AAA11101",
            AssistantIntent.REFUND_STATUS,
        ),
        # Customer cancellation and order-referenced payment/request queries
        ("Has my order been cancelled?", AssistantIntent.CUSTOMER_ORDER_QUERY),
        ("Was my cancellation approved?", AssistantIntent.CUSTOMER_REQUEST_STATUS),
        ("Is my cancellation pending?", AssistantIntent.CUSTOMER_REQUEST_STATUS),
        (
            "Check cancellation status for order ORD-20261226-AAA11101",
            AssistantIntent.CUSTOMER_REQUEST_STATUS,
        ),
        (
            "Check payment status for order ORD-20261226-AAA11101",
            AssistantIntent.PAYMENT_STATUS,
        ),
    ],
)
def test_policy_vs_personal_deposit_refund_and_cancellation_intents(
    message: str,
    expected_intent: AssistantIntent,
) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is expected_intent
    assert classifier.classify_intent(message) is expected_intent
    assert classify_intent(message) is expected_intent