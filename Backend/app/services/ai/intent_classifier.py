"""Deterministic customer intent classifier for the Jinjurli AI assistant."""

from enum import StrEnum
import re


class AssistantIntent(StrEnum):
    """Supported customer intent classifications for Jinjurli."""

    KNOWLEDGE_QUERY = "knowledge_query"
    PRODUCT_SEARCH = "product_search"
    PRODUCT_DETAILS = "product_details"
    PRODUCT_RECOMMENDATION = "product_recommendation"
    PRODUCT_COMPARISON = "product_comparison"
    UNKNOWN = "unknown"


_WORD_PATTERN = re.compile(r"[a-z0-9]+")
_LEADING_FILLER_PATTERN = re.compile(r"^(?:a|an|the|some|any|your|my|our|their)\s+")

_GREETING_PATTERN = re.compile(
    r"^(?:hi|hello|hey|good\s+(?:morning|afternoon|evening)|thanks|thank\s+you|"
    r"bye|goodbye|ok|okay|how\s+are\s+you|who\s+are\s+you)"
    r"(?:\s+(?:there|jinjurli|assistant|bot))?[!?.]*$"
)

_VAGUE_TARGETS: frozenset[str] = frozenset(
    {
        "it",
        "this",
        "that",
        "them",
        "these",
        "those",
        "something",
        "anything",
        "nothing",
        "stuff",
        "things",
        "one",
        "ones",
        "here",
        "there",
        "more",
        "info",
        "information",
        "details",
        "help",
        "me",
        "please",
    }
)

_KNOWLEDGE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:policy|policies|terms|conditions|rules|agreement|guidelines?|faq)\b"),
    re.compile(r"\b(?:cancellations?|cancel(?:ling|led)?|reschedul(?:e|ing))\b"),
    re.compile(r"\b(?:refunds?|refunded|reimburse(?:ment)?)\b"),
    re.compile(
        r"\b(?:late\s+fees?|late\s+returns?|overdue|penalt(?:y|ies)|"
        r"extend(?:ing)?\s+(?:my|the|a)?\s*rental|rental\s+extension)\b"
    ),
    re.compile(
        r"\b(?:damages?|damaged|broken|repair(?:s|ed)?|cleaning|wear\s+and\s+tear|"
        r"lost\s+(?:item|product)|loss\s+of)\b"
    ),
    re.compile(
        r"\b(?:deliver(?:y|ies|ing)?|shipping|dispatch(?:ed)?|pick\s?up|"
        r"return\s+(?:process|window|policy)|service\s+area|pin\s?codes?|"
        r"delivery\s+(?:fee|charge|charges|days|time|timeline)|free\s+delivery)\b"
    ),
    re.compile(
        r"\b(?:rental\s+duration|minimum\s+(?:rental\s+)?(?:days|duration|period)|"
        r"maximum\s+(?:rental\s+)?(?:days|duration|period)|how\s+long\s+can\s+i\s+rent)\b"
    ),
    re.compile(
        r"\b(?:kyc(?:\s+or\s+id\s+proof)?|id\s+proof|identity\s+verification|verification\s+process|"
        r"payment\s+(?:methods?|options?|modes?))\b"
    ),
    re.compile(
        r"\bhow\s+(?:does|do)\s+(?:leasyt|renting|rentals?|security\s+deposits?|deposits?)\s+work\b"
    ),
    re.compile(r"\bhow\s+to\s+rent\b"),
    re.compile(r"\b(?:when|how)\s+(?:will|do)\s+i\s+get\s+(?:my\s+)?(?:security\s+)?deposit\s+back\b"),
    re.compile(r"\b(?:about\s+leasyt|what\s+is\s+leasyt|contact\s+support|customer\s+support)\b"),
)

_KNOWLEDGE_HEAD_PATTERN = re.compile(
    r"^(?:policy|policies|terms|conditions|rules|cancellation|refund|late|overdue|"
    r"damage|repair|cleaning|delivery|shipping|dispatch|pickup|pick\s?up|return|"
    r"pincode|pin\s?code|service\s+area|rental\s+duration|rental\s+terms|kyc|"
    r"id\s+proof|verification|payment|leasyt|free\s+delivery|deposit\s+refund|"
    r"deposit\s+policy|security\s+deposit\s+policy)\b"
)

_COMPARISON_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bcompare\s+(?P<target>[^.?!;]{2,100})"),
    re.compile(r"\bcomparison\s+(?:of|between)\s+(?P<target>[^.?!;]{2,100})"),
    re.compile(r"\b(?P<left>[a-z0-9][a-z0-9\s\-']{0,50})\s+(?:vs\.?|versus)\s+(?P<right>[a-z0-9][a-z0-9\s\-']{0,50})\b"),
    re.compile(r"\bdifferences?\s+between\s+(?P<target>[^.?!;]{2,100})"),
    re.compile(
        r"\bwhich\s+(?:one\s+)?(?:is\s+)?(?:better|cheaper|more\s+affordable|worth\s+it)\b"
        r"[^.?!]{1,80}\b(?:or|between)\b"
    ),
    re.compile(r"\bhow\s+does\b[^.?!]{1,80}\bcompare\s+(?:to|with)\b"),
    re.compile(
        r"\bbetween\b[^.?!]{1,80}\band\b[^.?!]{0,40}\b"
        r"(?:which|better|prefer|choose|pick|cheaper)\b"
    ),
)

_RECOMMENDATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\brecommend(?:ations?|ed|ing)?\b"),
    re.compile(r"\bsuggest(?:ions?|ed|ing)?\b"),
    re.compile(r"\bwhat\s+should\s+i\s+rent\b"),
    re.compile(r"\bwhich\b[^.?!]{1,60}\bshould\s+i\s+(?:rent|get|pick|choose)\b"),
    re.compile(r"\bhelp\s+me\s+(?:choose|pick|decide)\b"),
    re.compile(r"\bwhat(?:'s|\s+is|\s+are)\s+the\s+best\b"),
    re.compile(r"\bbest\b[^.?!]{1,60}\b(?:to\s+rent|for\s+rent|for\s+(?:a|an|my|the)\b)"),
    re.compile(
        r"\b(?:top|popular|most\s+popular)\s+"
        r"(?:picks?|recommendations?|options?|choices?|rentals?|items?|products?)\b"
    ),
)

_DETAILS_TARGET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:daily\s+)?(?:rental\s+)?(?:price|pricing|cost|rate|rates)\s+(?:of|for)\s+"
        r"(?P<target>[^.?!,;]{2,80})"
    ),
    re.compile(
        r"\bhow\s+much\s+(?:is|are|does)\s+(?P<target>[^.?!,;]{2,80}?)\s+"
        r"(?:cost|to\s+rent|per\s+day|a\s+day|daily)\b"
    ),
    re.compile(r"\bhow\s+much\s+to\s+rent\s+(?P<target>[^.?!,;]{2,80})"),
    re.compile(r"\b(?:security\s+)?deposit\s+(?:of|for)\s+(?P<target>[^.?!,;]{2,80})"),
    re.compile(
        r"\bhow\s+much\s+(?:is|for)\s+(?:the\s+)?(?:security\s+)?deposit\s+(?:of|for)\s+"
        r"(?P<target>[^.?!,;]{2,80})"
    ),
    re.compile(
        r"\b(?:is)\s+(?P<target>[^.?!,;]{2,80}?)\s+(?:available|in\s+stock|out\s+of\s+stock)\b"
    ),
    re.compile(
        r"\b(?:are)\s+(?:the|these|those)\s+(?P<target>[^.?!,;]{2,80}?)\s+"
        r"(?:available|in\s+stock|out\s+of\s+stock)\b"
    ),
    re.compile(r"\b(?:check\s+)?availability\s+(?:of|for)\s+(?P<target>[^.?!,;]{2,80})"),
    re.compile(
        r"\bhow\s+many\s+(?P<target>[^.?!,;]{2,80}?)\s+(?:are\s+)?(?:available|in\s+stock|left)\b"
    ),
    re.compile(
        r"\b(?:details|more\s+info(?:rmation)?|specifications?|specs|attributes?|features?)\s+"
        r"(?:of|for|about|on)\s+(?P<target>[^.?!,;]{2,80})"
    ),
    re.compile(r"\btell\s+me\s+(?:more\s+)?about\s+(?P<target>[^.?!,;]{2,80})"),
    re.compile(
        r"\bwhat\s+(?:size|sizes|color|colour|material|weight|dimensions?|brand|model)\s+"
        r"(?:is|are|does)\s+(?P<target>[^.?!,;]{2,80})"
    ),
    re.compile(
        r"\bdoes\s+(?P<target>[^.?!,;]{2,80}?)\s+(?:come\s+with|include)\b"
    ),
)

_SEARCH_EXPLICIT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:search(?:\s+for)?|browse|list|show\s+me|show|display|find)\s+"
        r"(?P<target>[^.?!,;]{2,80})"
    ),
    re.compile(
        r"\b(?:do\s+you\s+have|have\s+you\s+got|got\s+any|are\s+there\s+any)\s+"
        r"(?P<target>[^.?!,;]{2,80})"
    ),
    re.compile(
        r"\b(?:what|which)\s+(?P<target>[^.?!,;]{2,60}?)\s+"
        r"(?:do\s+you\s+have|can\s+i\s+rent|are\s+available\s+to\s+rent|are\s+for\s+rent)\b"
    ),
    re.compile(
        r"\b(?P<target>[a-z0-9][a-z0-9\s\-']{1,50}?)\s+(?:available\s+)?(?:for|to)\s+rent\b"
    ),
)

_SEARCH_SOFT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:look\s+for|looking\s+for)\s+(?P<target>[^.?!,;]{2,80})"),
    re.compile(r"\bi\s+(?:want|need|would\s+like|'d\s+like)\s+to\s+rent\s+(?P<target>[^.?!,;]{2,80})"),
)

_RECOMMENDATION_SIGNAL_IN_TARGET = re.compile(
    r"\b(?:recommend(?:ations?|ed)?|suggest(?:ions?|ed)?|best|top\s+picks?|popular)\b"
)


class IntentClassifier:
    """Rule-based deterministic classifier for customer messages."""

    DEFAULT_MAX_MESSAGE_LENGTH: int = 2000

    def __init__(self, max_message_length: int = DEFAULT_MAX_MESSAGE_LENGTH) -> None:
        """Initialize the classifier with a bounded input length limit."""
        if (
            isinstance(max_message_length, bool)
            or not isinstance(max_message_length, int)
            or max_message_length < 1
        ):
            raise ValueError("max_message_length must be a positive integer.")
        self._max_length = max_message_length

    def classify(self, message: str | None) -> AssistantIntent:
        """Classify a customer message into a conservative AssistantIntent."""
        if not isinstance(message, str):
            return AssistantIntent.UNKNOWN

        if len(message) > self._max_length * 2:
            return AssistantIntent.UNKNOWN

        normalized = " ".join(message.split())
        if not normalized or len(normalized) > self._max_length:
            return AssistantIntent.UNKNOWN

        text = normalized.lower()
        if _GREETING_PATTERN.fullmatch(text):
            return AssistantIntent.UNKNOWN

        if len(_WORD_PATTERN.findall(text)) < 2:
            return AssistantIntent.UNKNOWN

        matched_intents: set[AssistantIntent] = set()

        if self._matches_knowledge(text):
            matched_intents.add(AssistantIntent.KNOWLEDGE_QUERY)

        if self._matches_comparison(text):
            matched_intents.add(AssistantIntent.PRODUCT_COMPARISON)

        has_recommendation = self._matches_recommendation(text)
        if has_recommendation:
            matched_intents.add(AssistantIntent.PRODUCT_RECOMMENDATION)

        if self._matches_details(text):
            matched_intents.add(AssistantIntent.PRODUCT_DETAILS)

        if self._matches_search(text, has_recommendation=has_recommendation):
            matched_intents.add(AssistantIntent.PRODUCT_SEARCH)

        if len(matched_intents) == 1:
            return next(iter(matched_intents))

        return AssistantIntent.UNKNOWN

    @staticmethod
    def _matches_knowledge(text: str) -> bool:
        """Return True if the message raises a LEASYT policy or FAQ query."""
        return any(pattern.search(text) is not None for pattern in _KNOWLEDGE_PATTERNS)

    @classmethod
    def _matches_comparison(cls, text: str) -> bool:
        """Return True if the message asks to compare specific products."""
        for pattern in _COMPARISON_PATTERNS:
            match = pattern.search(text)
            if match is None:
                continue
            group_dict = match.groupdict()
            if "target" in group_dict and not cls._is_specific_target(group_dict["target"]):
                continue
            if "left" in group_dict and (
                not cls._is_specific_target(group_dict["left"])
                or not cls._is_specific_target(group_dict["right"])
            ):
                continue
            return True
        return False

    @staticmethod
    def _matches_recommendation(text: str) -> bool:
        """Return True if the message asks for product recommendations."""
        return any(pattern.search(text) is not None for pattern in _RECOMMENDATION_PATTERNS)

    @classmethod
    def _matches_details(cls, text: str) -> bool:
        """Return True if the message asks about a specific product's attributes or stock."""
        for pattern in _DETAILS_TARGET_PATTERNS:
            match = pattern.search(text)
            if match is None:
                continue
            target = match.group("target")
            if cls._is_specific_target(target) and not cls._starts_with_knowledge_topic(target):
                return True
        return False

    @classmethod
    def _matches_search(cls, text: str, *, has_recommendation: bool) -> bool:
        """Return True if the message asks to search or browse catalogue products."""
        for pattern in _SEARCH_EXPLICIT_PATTERNS:
            match = pattern.search(text)
            if match is None:
                continue
            target = match.group("target")
            if not cls._is_specific_target(target):
                continue
            if cls._starts_with_knowledge_topic(target):
                continue
            if has_recommendation and _RECOMMENDATION_SIGNAL_IN_TARGET.search(target):
                continue
            return True

        if has_recommendation:
            return False

        for pattern in _SEARCH_SOFT_PATTERNS:
            match = pattern.search(text)
            if match is None:
                continue
            target = match.group("target")
            if cls._is_specific_target(target) and not cls._starts_with_knowledge_topic(target):
                return True

        return False

    @staticmethod
    def _normalize_target(target: str) -> str:
        """Strip punctuation and leading determiners from a matched target phrase."""
        cleaned = " ".join(_WORD_PATTERN.findall(target.lower()))
        return _LEADING_FILLER_PATTERN.sub("", cleaned).strip()

    @classmethod
    def _is_specific_target(cls, target: str) -> bool:
        """Return True if the target phrase refers to something beyond vague fillers."""
        normalized_target = cls._normalize_target(target)
        if not normalized_target:
            return False
        words = normalized_target.split()
        return any(word not in _VAGUE_TARGETS for word in words)

    @classmethod
    def _starts_with_knowledge_topic(cls, target: str) -> bool:
        """Return True if the target begins with a LEASYT policy or operations topic."""
        normalized_target = cls._normalize_target(target)
        normalized_target = re.sub(r"^(?:what|which|how)\s+", "", normalized_target)
        if not normalized_target:
            return False
        return _KNOWLEDGE_HEAD_PATTERN.search(normalized_target) is not None


_DEFAULT_CLASSIFIER = IntentClassifier()


def classify_intent(message: str | None) -> AssistantIntent:
    """Classify a customer message using the default IntentClassifier."""
    return _DEFAULT_CLASSIFIER.classify(message)