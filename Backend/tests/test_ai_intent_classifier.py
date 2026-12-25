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
    ],
)
def test_classifies_knowledge_queries(message: str) -> None:
    classifier = IntentClassifier()
    assert classifier.classify(message) is AssistantIntent.KNOWLEDGE_QUERY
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