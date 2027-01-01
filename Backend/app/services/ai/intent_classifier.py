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
    CUSTOMER_ORDER_QUERY = "customer_order_query"
    PAYMENT_STATUS = "payment_status"
    REFUND_STATUS = "refund_status"
    CUSTOMER_REQUEST_STATUS = "customer_request_status"
    UNKNOWN = "unknown"


class UnsupportedActionType(StrEnum):
    """Mutating or unavailable operations that Jinjurli cannot execute."""

    CANCEL_ORDER = "cancel_order"
    EXTEND_RENTAL = "extend_rental"
    INITIATE_REFUND = "initiate_refund"
    COMPLETE_RETURN_OR_PICKUP = "complete_return_or_pickup"
    MODIFY_ORDER_OR_RECORD = "modify_order_or_record"


_WORD_PATTERN = re.compile(r"[a-z0-9]+")
_LEADING_FILLER_PATTERN = re.compile(
    r"^(?:(?:a|an|the|some|any|your|my|our|their)(?:\s+|$))+"
)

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
        r"\b(?:bookings?|order\s+confirmation|booking\s+confirmation|"
        r"confirming\s+(?:an|my|the)\s+order)\b"
    ),
    re.compile(
        r"\b(?:late\s+fees?|late\s+returns?|overdue|penalt(?:y|ies)|"
        r"extend(?:ing)?\s+(?:my|the|a|an)?\s*rental|rental\s+extensions?|"
        r"rental\s+renewals?|renew(?:ing)?\s+(?:my|the|a|an)?\s*rental)\b"
    ),
    re.compile(
        r"\b(?:damages?|damaged|broken|repair(?:s|ed)?|cleaning|wear\s+and\s+tear|"
        r"(?:lost|missing|stolen)\s+(?:or\s+damaged\s+)?(?:item|items|product|products|rental|rentals)|"
        r"los(?:e|ing)\s+(?:a|an|the|my)?\s*(?:rented\s+)?(?:item|product|rental)|loss\s+of)\b"
    ),
    re.compile(
        r"\b(?:deliver(?:y|ies|ing)?|shipping|dispatch(?:ed)?|pick\s?up|"
        r"return\s+(?:process|procedures?|steps?|instructions?|window|policy|policies)|"
        r"return(?:ing)?\s+(?:an?\s+)?(?:item|product|rental)\s+late|"
        r"service\s+area|pin\s?codes?|"
        r"delivery\s+(?:fee|charge|charges|days|time|timeline)|free\s+delivery)\b"
    ),
    re.compile(
        r"\b(?:delayed\s+(?:booking|order\s+confirmation|delivery|pick\s?up|return)|"
        r"(?:booking|delivery|pick\s?up|return)\s+(?:is|are|gets?|was)\s+delayed)\b"
    ),
    re.compile(
        r"\b(?:rental\s+(?:duration|period|terms?|start\s+dates?|end\s+dates?|due\s+dates?)|"
        r"start\s+dates?|due\s+dates?|end\s+dates?|"
        r"minimum\s+(?:rental\s+)?(?:days|duration|period)|"
        r"maximum\s+(?:rental\s+)?(?:days|duration|period)|how\s+long\s+can\s+i\s+rent)\b"
    ),
    re.compile(
        r"\bwhen\s+(?:does|do)\s+(?:a|the|my)?\s*rental\s+(?:start|begin|end|expire)\b"
    ),
    re.compile(
        r"\bwhen\s+(?:is|are)\s+(?:a|the|my)?\s*(?:rented\s+)?(?:item|product|rental)\s+due(?:\s+back)?\b"
    ),
    re.compile(
        r"\b(?:kyc(?:\s+or\s+id\s+proof)?|id\s+proof|identity\s+verification|verification\s+process|"
        r"payment\s+(?:methods?|options?|modes?))\b"
    ),
    re.compile(
        r"\bhow\s+(?:does|do)\s+(?:leasyt|renting|rentals?|bookings?|order\s+confirmation|"
        r"returns?|rental\s+extensions?|rental\s+renewals?|delivery|pick\s?up|"
        r"cancellations?|refunds?|security\s+deposits?|deposits?)\s+work\b"
    ),
    re.compile(r"\bhow\s+to\s+(?:rent|book|cancel|return|extend|renew|request\s+a\s+refund)\b"),
    re.compile(
        r"\b(?:when|how)\s+(?:will|do)\s+customers?\s+(?:get|receive)\s+"
        r"(?:the|their)?\s*(?:security\s+)?deposits?\s+back\b"
    ),
    re.compile(
        r"\b(?:when|how)\s+(?:will|is|are|do|does)\s+(?:a|the|your)?\s*(?:security\s+)?deposits?\s+"
        r"(?:be\s+)?(?:returned|refunded|released|handled|calculated|charged|held|collected)\b"
    ),
    re.compile(
        r"\bhow\s+(?:is|are)\s+(?:a|the|your)?\s*(?:security\s+)?deposits?\s+"
        r"(?:handled|returned|refunded|released|calculated|charged|held)\b"
    ),
    re.compile(
        r"\bwhat\s+(?:is|does)\s+(?:the|a)\s+(?:sample\s+)?(?:security\s+)?deposit(?:\s+(?:policy|mean|amount))?\??$"
    ),
    re.compile(r"\b(?:about\s+leasyt|what\s+is\s+leasyt|contact\s+support|customer\s+support)\b"),
    re.compile(r"\bwhat\s+actions?\s+can\s+(?:i|customers?)\s+perform\b"),
)

_HOWTO_KNOWLEDGE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\bhow\s+(?:do|can|should|would|could)\s+i\s+"
        r"(?:book|place\s+an\s+order|cancel|return|extend|renew|request\s+a\s+refund|"
        r"(?:get|receive)\s+(?:a|my|the)?\s*(?:security\s+)?deposit\s+back|"
        r"make\s+a\s+payment|track\s+(?:an|my)\s+order|"
        r"change\s+my\s+(?:delivery\s+address|rental\s+dates|order)|"
        r"submit\s+a\s+(?:cancellation|return|extension)\s+request)\b"
    ),
    re.compile(
        r"\bcan\s+i\s+(?:book|cancel|return|extend|renew|reschedule|"
        r"request\s+a\s+refund|get\s+a\s+refund|"
        r"change\s+my\s+(?:delivery\s+address|rental\s+dates|order))\b"
    ),
)

_KNOWLEDGE_HEAD_PATTERN = re.compile(
    r"^(?:policy|policies|terms|conditions|rules|late|overdue|"
    r"cancellations?|refunds?|bookings?|order\s+confirmation|"
    r"rental\s+extensions?|rental\s+renewals?|rental\s+start|rental\s+period|"
    r"due\s+dates?|end\s+dates?|start\s+dates?|"
    r"damages?|damaged|lost|broken|repair|cleaning|delivery|shipping|dispatch|"
    r"pickup|pick\s?up|return|returns|pincode|pin\s?code|service\s+area|"
    r"rental\s+duration|rental\s+terms|kyc|id\s+proof|verification|payment|"
    r"leasyt|free\s+delivery|deposit\s+refund|deposit\s+policy|"
    r"security\s+deposit(?:\s+policy)?|deposits?)\b"
)

_UNSUPPORTED_ACTION_EXCLUSIONS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"^(?:how\s+(?:do|can|should|would|could|to)\b|(?:can|could|may)\s+i\b|"
        r"am\s+i\s+(?:able|allowed|eligible)\s+to\b|"
        r"is\s+it\s+possible\s+(?:for\s+me\s+)?to\b|"
        r"what\s+is\s+the\s+(?:status|policy|process|procedure|rule|timeline)\b|"
        r"what\s+happens\s+if\b|(?:has|was|is|were|have|did)\s+(?:my|the)\b)"
    ),
    re.compile(
        r"\b(?:how\s+(?:do|can|should|would|could|to)\s+"
        r"(?:i|we|a\s+customer)?\s*(?:book|cancel|return|extend|renew|request|change|modify|update)|"
        r"what\s+happens\s+if\b)\b"
    ),
)

_ACTION_LEAD_IN = (
    r"(?:^|[.!?]\s*|(?:please|kindly|can\s+you|could\s+you|would\s+you|will\s+you|"
    r"i\s+(?:(?:want|need)\s+to|(?:want|need|would\s+like|'d\s+like)(?:\s+you)?\s+to)|"
    r"help\s+me)\s+)"
)
_ASSISTANT_REQUEST_LEAD_IN = (
    r"(?:^|[.!?]\s*|(?:please|kindly|can\s+you|could\s+you|would\s+you|will\s+you|"
    r"i\s+(?:want|need|would\s+like|'d\s+like)\s+you\s+to)\s+)"
)
_ORDER_REF_TOKEN = r"ORD-\d{8}-[A-F0-9]{8}"

_UNSUPPORTED_ACTION_PATTERNS: tuple[tuple[UnsupportedActionType, re.Pattern[str]], ...] = (
    (
        UnsupportedActionType.CANCEL_ORDER,
        re.compile(
            rf"(?:{_ACTION_LEAD_IN}cancel\s+(?:my\s+|the\s+|this\s+)?(?:rental\s+)?(?:order|booking|rental)\b"
            rf"|\bcancel\s+(?:order\s+)?{_ORDER_REF_TOKEN}\b)",
            re.IGNORECASE,
        ),
    ),
    (
        UnsupportedActionType.EXTEND_RENTAL,
        re.compile(
            rf"(?:{_ACTION_LEAD_IN}(?:extend|renew)\s+(?:my\s+|the\s+|this\s+)?(?:rental|order|booking|period|duration)\b"
            rf"|\b(?:extend|renew)\s+(?:order\s+)?{_ORDER_REF_TOKEN}\b)",
            re.IGNORECASE,
        ),
    ),
    (
        UnsupportedActionType.INITIATE_REFUND,
        re.compile(
            rf"(?:{_ACTION_LEAD_IN}(?:initiate|process|issue|send|trigger|approve|give\s+me|release)\s+"
            r"(?:a\s+|my\s+|the\s+)?(?:security\s+deposit\s+|deposit\s+)?refund\b"
            rf"|{_ASSISTANT_REQUEST_LEAD_IN}refund\s+(?:my\s+|the\s+|this\s+)?"
            r"(?:order|payment|deposit|security\s+deposit|amount|money)\b"
            rf"|\brefund\s+(?:order\s+)?{_ORDER_REF_TOKEN}\b)",
            re.IGNORECASE,
        ),
    ),
    (
        UnsupportedActionType.COMPLETE_RETURN_OR_PICKUP,
        re.compile(
            rf"(?:{_ACTION_LEAD_IN}(?:complete|process|mark|finalize|finish)\s+"
            r"(?:my\s+|the\s+|this\s+)?(?:return|pick\s?up)\b"
            rf"|{_ACTION_LEAD_IN}(?:schedule|arrange|book|set\s+up)\s+"
            r"(?:a\s+|my\s+|the\s+)?(?:return(?:\s+pick\s?up)?|pick\s?up)\b)",
            re.IGNORECASE,
        ),
    ),
    (
        UnsupportedActionType.MODIFY_ORDER_OR_RECORD,
        re.compile(
            rf"(?:{_ACTION_LEAD_IN}(?:change|modify|update|edit|reschedule)\s+"
            r"(?:my\s+|the\s+|this\s+)?(?:order|booking|rental(?:\s+dates?)?|"
            r"delivery\s+address|address|phone(?:\s+number)?|email|profile|account|"
            r"customer\s+record|record)\b"
            rf"|\b(?:change|modify|update|edit|reschedule)\s+(?:order\s+)?{_ORDER_REF_TOKEN}\b"
            rf"|{_ASSISTANT_REQUEST_LEAD_IN}(?:place|create|confirm|book|reserve)\s+"
            r"(?:an\s+|my\s+|this\s+|the\s+)?(?:order|booking|rental|item|product)\s+(?:for\s+me|now)\b"
            r"|\b(?:can|could|would|will)\s+you\s+(?:place\s+an\s+order|"
            r"book\s+(?:this|it|a\s+product)|reserve\s+(?:this|it))\b)",
            re.IGNORECASE,
        ),
    ),
)

_CAPABILITY_QUERY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\bwhat\s+(?:actions?|operations?|things?|tasks?)\s+can\s+"
        r"(?:you|jinjurli|the\s+assistant)\s+(?:do|perform|handle|help\s+with)\b"
    ),
    re.compile(
        r"\bwhat\s+can(?:not|'t)\s+(?:you|jinjurli|the\s+assistant)\s+(?:do|perform|handle)\b"
    ),
    re.compile(r"\bwhat\s+can\s+(?:you|jinjurli)\s+(?:do|help\s+(?:me\s+)?with)\b"),
    re.compile(
        r"\b(?:can|could)\s+(?:you|jinjurli)\s+(?:perform|make|do)\s+"
        r"(?:actions?|changes?|updates?)\s+(?:on|to)\s+my\s+(?:order|account|rental)\b"
    ),
    re.compile(
        r"\bwhat\s+(?:should\s+i|can\s+i)\s+do\s+(?:when|if)\s+"
        r"(?:an\s+)?(?:action|operation|feature)\s+is\s+"
        r"(?:unavailable|not\s+supported|unsupported)\b"
    ),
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
        r"\b(?:search(?:\s+for)?|browse|list|show(?:\s+me)?|display|find(?:\s+me)?)\s+"
        r"(?P<target>[^.?!,;]{2,80})"
    ),
    re.compile(
        r"\btell\s+me\s+(?!(?:more\s+)?about\b|(?:if|whether|how|why|when|where|who)\b|(?:my|our)\b|"
        r"(?:the\s+)?(?:daily\s+)?(?:rental\s+)?(?:price|pricing|cost|rate|rates|"
        r"(?:security\s+)?deposit|availability|details|more\s+info(?:rmation)?|"
        r"specifications?|specs|attributes?|features?|differences?|comparison)\b)"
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

_HOWTO_PREFIX_PATTERN = re.compile(
    r"\bhow\s+(?:do|can|should|would|could|to)\s+(?:i\s+)?$"
)

_VAGUE_REFUND_REQUEST_PATTERN = re.compile(
    r"^i\s+(?:want|need)\s+(?:a\s+)?refund[.!?]*$"
)

_ORDER_MODIFIER = r"(?:(?:recent|active|current|past|previous|latest|last|rental)\s+)?"
_PAYMENT_MODIFIER = (
    r"(?:(?:order|rental|deposit|security\s+deposit|upi|card|online|"
    r"last|latest|recent)\s+)?"
)
_ORDER_REFERENCE_PATTERN = r"(?i:ORD-\d{8}-[A-F0-9]{8})"
_REFUND_MODIFIER = (
    r"(?:(?:order|deposit|security\s+deposit|rental|last|latest|recent)\s+)?"
)
_REQUEST_TYPE_QUALIFIER = (
    r"(?:(?:order\s+)?cancellation|cancel|return|pickup|"
    r"(?:rental\s+|tenure\s+)?extension|submitted|open|pending|last|latest|recent)"
)

_CUSTOMER_ORDER_QUERY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        rf"^(?:my\s+{_ORDER_MODIFIER}orders|"
        rf"my\s+{_ORDER_MODIFIER}order\s+(?:details?|status|history))[.?!]*$"
    ),
    re.compile(
        rf"\b(?:show(?:\s+me)?|list|view|get|check|fetch|see|display|"
        rf"what\s+(?:is|are)(?:\s+the\s+status\s+of)?|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        rf"my\s+{_ORDER_MODIFIER}orders?"
        r"(?!\s*(?:payment|refund|cancellation|return|extension|request)\b)"
        r"(?:\s+(?:details?|status|history))?\b"
    ),
    re.compile(
        rf"\b(?:(?:what(?:'s|\s+is|\s+are)|check|show(?:\s+me)?|get|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?)\s+(?:the\s+)?)?"
        rf"(?:status|details?|update|tracking)\s+(?:of|for|on)\s+"
        rf"my\s+{_ORDER_MODIFIER}order\b"
        r"(?!\s*(?:payment|refund|cancellation|return|extension|request)\b)"
    ),
    re.compile(
        rf"\btrack(?:ing)?\s+my\s+{_ORDER_MODIFIER}order\b"
        r"(?!\s*(?:payment|refund)\b)"
    ),
    re.compile(rf"\bwhere(?:'s|\s+is)\s+my\s+{_ORDER_MODIFIER}order\b"),
    re.compile(
        rf"\b(?:has|is|was)\s+my\s+{_ORDER_MODIFIER}order\s+"
        r"(?:been\s+)?(?:cancelled|canceled|delivered|dispatched|shipped|picked\s+up|"
        r"out\s+for\s+delivery|confirmed|packed)\b"
    ),
    re.compile(
        rf"\b(?:has|is|was)\s+my\s+(?:order|booking)\s+"
        rf"{_ORDER_REFERENCE_PATTERN}\s+(?:been\s+)?"
        r"(?:cancelled|canceled|delivered|dispatched|shipped|"
        r"picked\s+up|confirmed|packed)\b"
    ),
    re.compile(
        rf"\bwhen\s+(?:will|is)\s+my\s+{_ORDER_MODIFIER}order\s+"
        r"(?:be\s+)?(?:delivered|shipped|dispatched|arriving|arrive|come|coming)\b"
    ),
    re.compile(
        r"\bdo\s+i\s+have\s+any\s+(?:(?:active|current|open|pending|recent)\s+)?"
        r"(?:rental\s+)?orders?\b"
    ),
)

_ORDER_REFERENCE_QUERY_PATTERN = re.compile(
    rf"\b(?:(?:what(?:'s|\s+is|\s+are)|show(?:\s+me)?|check|view|get|"
    rf"display|find|track(?:ing)?|tell\s+me(?:\s+(?:more\s+)?about)?)\s+)?"
    rf"(?:(?:the\s+)?(?:status|details?|update|tracking)\s+(?:of|for|on)\s+)?"
    rf"(?:my\s+)?(?:order\s+)?{_ORDER_REFERENCE_PATTERN}\b"
)

_PAYMENT_STATUS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(rf"^(?:my\s+{_PAYMENT_MODIFIER}payment\s+status)[.?!]*$"),
    re.compile(
        rf"\b(?:did|was|has|is)\s+my\s+{_PAYMENT_MODIFIER}"
        r"(?:payment|transaction)\s+(?:succeed(?:ed)?|go\s+through|"
        r"gone\s+through|complete(?:d)?|confirm(?:ed)?|process(?:ed)?|"
        r"verif(?:ied|y)|clear(?:ed)?|fail(?:ed)?|pending|successful|"
        r"received|settled|approved|declined)\b"
    ),
    re.compile(
        rf"\b(?:has|was)\s+my\s+{_PAYMENT_MODIFIER}"
        r"(?:payment|transaction)\s+been\s+(?:received|confirmed|completed|"
        r"processed|verified|settled|credited)\b"
    ),
    re.compile(
        rf"\b(?:what(?:'s|\s+is)(?:\s+the)?|check|show(?:\s+me)?|get|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?|verify)\s+"
        rf"(?:the\s+status\s+of\s+)?my\s+"
        rf"(?:(?:order|refund)\s+and\s+(?:my\s+)?)?{_PAYMENT_MODIFIER}"
        r"(?:payment|transaction)(?:\s+status|\s+details)?\b"
    ),
    re.compile(
        rf"\b(?:status|confirmation)\s+(?:of|for|on)\s+my\s+"
        rf"(?:(?:order|refund)\s+and\s+(?:my\s+)?)?{_PAYMENT_MODIFIER}"
        r"(?:payment|transaction)\b"
    ),
    re.compile(
        rf"\bmy\s+{_PAYMENT_MODIFIER}(?:payment|transaction)\s+"
        r"(?:is|was|still\s+is|is\s+still|shows?|looks?)\s+(?:still\s+)?"
        r"(?:pending|processing|stuck|failed|declined|unconfirmed|"
        r"completed|confirmed)\b"
    ),
    re.compile(
        rf"\bwhy\s+is\s+my\s+{_PAYMENT_MODIFIER}(?:payment|transaction)\s+"
        r"(?:still\s+)?(?:pending|processing|failing|failed|declined|stuck|unconfirmed)\b"
    ),
    re.compile(
        rf"\b(?:what(?:'s|\s+is)(?:\s+the)?|check|show(?:\s+me)?|get|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?|verify)\s+"
        rf"(?:the\s+status\s+(?:of|for|on)\s+)?(?:my\s+|the\s+)?"
        rf"{_PAYMENT_MODIFIER}(?:payment|transaction)(?:\s+status|\s+details)?\s+"
        rf"(?:for|of|on)\s+(?:order\s+)?{_ORDER_REFERENCE_PATTERN}\b"
    ),
)

_DEPOSIT_REFUND_TARGET = (
    r"(?:security\s+)?deposit(?!\s*(?:payment|transaction)\b)(?:\s+refund)?"
)

_REFUND_STATUS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(rf"^(?:my\s+{_REFUND_MODIFIER}refund\s+status)[.?!]*$"),
    re.compile(
        rf"^(?:my\s+{_DEPOSIT_REFUND_TARGET}\s+status)[.?!]*$"
    ),
    re.compile(
        rf"\bwhere(?:'s|\s+is)\s+my\s+"
        rf"(?:order\s+and\s+(?:my\s+)?)?{_REFUND_MODIFIER}refund\b"
    ),
    re.compile(
        rf"\bwhere(?:'s|\s+is)\s+my\s+"
        rf"(?:order\s+and\s+(?:my\s+)?)?{_DEPOSIT_REFUND_TARGET}\b"
    ),
    re.compile(
        rf"\bwhen\s+(?:will|can)\s+i\s+(?:get|receive)\s+my\s+"
        rf"{_REFUND_MODIFIER}refund\b"
    ),
    re.compile(
        rf"\b(?:when\s+(?:will|can)\s+i\s+(?:get|receive)|"
        rf"(?:did|have)\s+i\s+(?:get|receive|received))\s+my\s+"
        rf"{_DEPOSIT_REFUND_TARGET}(?:\s+back)?\b"
    ),
    re.compile(
        rf"\bwhen\s+(?:will|is)\s+my\s+{_DEPOSIT_REFUND_TARGET}\s+"
        r"(?:be\s+)?(?:refunded|returned|released|processed|credited)\b"
    ),
    re.compile(
        rf"\b(?:what(?:'s|\s+is)(?:\s+the)?|check|show(?:\s+me)?|get|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        rf"(?:the\s+status\s+of\s+)?my\s+"
        rf"(?:(?:order|payment)\s+and\s+(?:my\s+)?)?{_REFUND_MODIFIER}"
        r"refund(?:\s+status|\s+details)?\b"
    ),
    re.compile(
        rf"\b(?:what(?:'s|\s+is)(?:\s+the)?|check|show(?:\s+me)?|get|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        rf"(?:the\s+status\s+of\s+)?my\s+"
        rf"{_DEPOSIT_REFUND_TARGET}(?:\s+status|\s+details)?\b"
    ),
    re.compile(rf"\btrack\s+my\s+{_REFUND_MODIFIER}refund\b"),
    re.compile(
        rf"\b(?:status|update)\s+(?:of|on|for)\s+my\s+"
        rf"(?:(?:order|payment)\s+and\s+(?:my\s+)?)?{_REFUND_MODIFIER}refund\b"
    ),
    re.compile(
        rf"\b(?:status|update)\s+(?:of|on|for)\s+my\s+"
        rf"{_DEPOSIT_REFUND_TARGET}\b"
    ),
    re.compile(
        rf"\b(?:has|was|is)\s+my\s+{_REFUND_MODIFIER}refund\s+(?:been\s+)?"
        r"(?:processed|completed|credited|issued|initiated|approved|"
        r"settled|sent|transferred|pending|delayed)\b"
    ),
    re.compile(
        rf"\b(?:has|was|is)\s+my\s+{_DEPOSIT_REFUND_TARGET}\s+(?:been\s+)?"
        r"(?:refunded|returned|released|credited|processed|completed|approved|"
        r"settled|pending|delayed|held)\b"
    ),
    re.compile(
        rf"\b(?:did|have)\s+i\s+(?:get|receive|received)\s+my\s+"
        rf"{_REFUND_MODIFIER}refund\b"
    ),
    re.compile(
        rf"\bmy\s+{_REFUND_MODIFIER}refund\s+"
        r"(?:is|was|still\s+is|is\s+still)\s+(?:still\s+)?"
        r"(?:pending|processing|delayed|stuck|not\s+received|"
        r"not\s+credited|completed)\b"
    ),
    re.compile(
        rf"\bmy\s+{_DEPOSIT_REFUND_TARGET}\s+"
        r"(?:is|was|still\s+is|is\s+still)\s+(?:still\s+)?"
        r"(?:pending|processing|delayed|stuck|not\s+received|not\s+returned|"
        r"not\s+refunded|not\s+credited|refunded|returned|completed)\b"
    ),
    re.compile(
        rf"\b(?:why\s+is|what\s+happened\s+to)\s+my\s+"
        rf"{_REFUND_MODIFIER}refund\b"
    ),
    re.compile(
        rf"\b(?:why\s+is|what\s+happened\s+to)\s+my\s+"
        rf"{_DEPOSIT_REFUND_TARGET}\b"
    ),
    re.compile(
        rf"\b(?:what(?:'s|\s+is)(?:\s+the)?|check|show(?:\s+me)?|get|where(?:'s|\s+is)|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        rf"(?:the\s+)?(?:status\s+(?:of|for|on)\s+)?(?:my\s+|the\s+)?"
        rf"(?:{_REFUND_MODIFIER}refund|{_DEPOSIT_REFUND_TARGET})"
        rf"(?:\s+status|\s+details)?\s+"
        rf"(?:for|of|on)\s+(?:order\s+)?{_ORDER_REFERENCE_PATTERN}\b"
    ),
)

_CUSTOMER_REQUEST_STATUS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        rf"^my\s+{_REQUEST_TYPE_QUALIFIER}\s+requests?\s+"
        r"(?:status|update|progress)[.?!]*$"
    ),
    re.compile(
        r"^my\s+(?:(?:order\s+)?cancellation|(?:rental\s+|tenure\s+)?extension)\s+"
        r"(?:status|update|progress)[.?!]*$"
    ),
    re.compile(
        rf"\b(?:what(?:'s|\s+is)(?:\s+the)?|check|show(?:\s+me)?|get|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        rf"(?:the\s+)?(?:status|update|progress)\s+(?:of|on|for)\s+my\s+"
        rf"(?:{_REQUEST_TYPE_QUALIFIER}\s+)?requests?\b"
    ),
    re.compile(
        r"\b(?:what(?:'s|\s+is)(?:\s+the)?|check|show(?:\s+me)?|get|"
        r"tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        r"(?:the\s+)?(?:status|update|progress)\s+(?:of|on|for)\s+my\s+"
        r"(?:(?:order\s+)?cancellation|(?:rental\s+|tenure\s+)?extension)\b"
    ),
    re.compile(
        rf"\bwhat(?:'s|\s+is)\s+my\s+{_REQUEST_TYPE_QUALIFIER}\s+request\s+status\b"
    ),
    re.compile(
        r"\bwhat(?:'s|\s+is)\s+my\s+"
        r"(?:(?:order\s+)?cancellation|(?:rental\s+|tenure\s+)?extension)\s+status\b"
    ),
    re.compile(
        rf"\b(?:check|show(?:\s+me)?|view|get|tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        rf"my\s+{_REQUEST_TYPE_QUALIFIER}\s+requests?(?:\s+status)?\b"
    ),
    re.compile(
        r"\b(?:check|show(?:\s+me)?|view|get|tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        r"my\s+(?:(?:order\s+)?cancellation|(?:rental\s+|tenure\s+)?extension)"
        r"(?:\s+status)?\b"
    ),
    re.compile(
        rf"\b(?:has|was|is)\s+my\s+(?:{_REQUEST_TYPE_QUALIFIER}\s+)?requests?\s+"
        r"(?:been\s+)?(?:approved|accepted|rejected|declined|denied|processed|"
        r"completed|confirmed|pending|under\s+review|in\s+progress)\b"
    ),
    re.compile(
        r"\b(?:has|was|is)\s+my\s+(?:(?:order\s+)?cancellation|return|"
        r"(?:rental\s+|tenure\s+)?extension)\s+"
        r"(?:been\s+)?(?:approved|accepted|rejected|declined|denied|processed|"
        r"completed|confirmed|pending|under\s+review|in\s+progress)\b"
    ),
    re.compile(
        rf"\bwhat\s+happened\s+to\s+my\s+(?:{_REQUEST_TYPE_QUALIFIER}\s+)?requests?\b"
    ),
    re.compile(
        r"\bwhat\s+happened\s+to\s+my\s+"
        r"(?:(?:order\s+)?cancellation|(?:rental\s+|tenure\s+)?extension)\b"
    ),
    re.compile(
        rf"\b(?:any\s+update\s+on|why\s+is)\s+my\s+"
        rf"(?:{_REQUEST_TYPE_QUALIFIER}\s+)?requests?"
        r"(?:\s+(?:still\s+)?(?:pending|under\s+review))?\b"
    ),
    re.compile(
        r"\b(?:any\s+update\s+on|why\s+is)\s+my\s+"
        r"(?:(?:order\s+)?cancellation|(?:rental\s+|tenure\s+)?extension)"
        r"(?:\s+(?:still\s+)?(?:pending|under\s+review))?\b"
    ),
    re.compile(
        rf"\bmy\s+{_REQUEST_TYPE_QUALIFIER}\s+request\s+"
        r"(?:is|was|is\s+still)\s+(?:still\s+)?"
        r"(?:pending|under\s+review|approved|rejected|delayed)\b"
    ),
    re.compile(
        r"\bmy\s+(?:(?:order\s+)?cancellation|(?:rental\s+|tenure\s+)?extension)\s+"
        r"(?:is|was|is\s+still)\s+(?:still\s+)?"
        r"(?:pending|under\s+review|approved|rejected|delayed)\b"
    ),
    re.compile(
        rf"\b(?:what(?:'s|\s+is)(?:\s+the)?|check|show(?:\s+me)?|get|"
        rf"tell\s+me(?:\s+(?:more\s+)?about)?)\s+"
        rf"(?:the\s+)?(?:status\s+(?:of|for|on)\s+)?(?:my\s+|the\s+)?"
        rf"(?:(?:{_REQUEST_TYPE_QUALIFIER}\s+)?requests?(?:\s+(?:status|details?|update|progress))?|"
        r"(?:order\s+)?cancellation(?:\s+(?:status|details?|update|progress))?|"
        r"(?:rental\s+|tenure\s+)?extension(?:\s+(?:status|details?|update|progress))?)\s+"
        rf"(?:for|of|on)\s+(?:order\s+)?{_ORDER_REFERENCE_PATTERN}\b"
    ),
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

    def _normalize_message(self, message: str | None) -> str | None:
        if not isinstance(message, str):
            return None
        if len(message) > self._max_length * 2:
            return None
        normalized = " ".join(message.split())
        if not normalized or len(normalized) > self._max_length:
            return None
        return normalized.lower()

    def classify_unsupported_action(
        self, message: str | None
    ) -> UnsupportedActionType | None:
        """Identify requests asking Jinjurli to execute unsupported mutating operations."""
        text = self._normalize_message(message)
        if text is None or len(_WORD_PATTERN.findall(text)) < 2:
            return None

        if any(pattern.search(text) is not None for pattern in _UNSUPPORTED_ACTION_EXCLUSIONS):
            return None

        for action_type, pattern in _UNSUPPORTED_ACTION_PATTERNS:
            if pattern.search(text) is not None:
                return action_type

        return None

    def is_capability_query(self, message: str | None) -> bool:
        """Return True if the user is asking what actions Jinjurli can or cannot perform."""
        text = self._normalize_message(message)
        if text is None or len(_WORD_PATTERN.findall(text)) < 2:
            return False
        return any(pattern.search(text) is not None for pattern in _CAPABILITY_QUERY_PATTERNS)

    def classify(self, message: str | None) -> AssistantIntent:
        """Classify a customer message into a conservative AssistantIntent."""
        text = self._normalize_message(message)
        if text is None:
            return AssistantIntent.UNKNOWN

        if _GREETING_PATTERN.fullmatch(text):
            return AssistantIntent.UNKNOWN

        if len(_WORD_PATTERN.findall(text)) < 2:
            return AssistantIntent.UNKNOWN

        if _VAGUE_REFUND_REQUEST_PATTERN.fullmatch(text):
            return AssistantIntent.UNKNOWN

        if self.classify_unsupported_action(text) is not None:
            return AssistantIntent.UNKNOWN

        if self.is_capability_query(text):
            return AssistantIntent.UNKNOWN

        matched_intents: set[AssistantIntent] = set()
        customer_status_spans: list[tuple[int, int]] = []

        order_spans = self._collect_customer_status_spans(
            text, _CUSTOMER_ORDER_QUERY_PATTERNS
        )
        if order_spans:
            matched_intents.add(AssistantIntent.CUSTOMER_ORDER_QUERY)
            customer_status_spans.extend(order_spans)

        payment_spans = self._collect_customer_status_spans(
            text, _PAYMENT_STATUS_PATTERNS
        )
        if payment_spans:
            matched_intents.add(AssistantIntent.PAYMENT_STATUS)
            customer_status_spans.extend(payment_spans)

        refund_spans = self._collect_customer_status_spans(
            text, _REFUND_STATUS_PATTERNS
        )
        if refund_spans:
            matched_intents.add(AssistantIntent.REFUND_STATUS)
            customer_status_spans.extend(refund_spans)

        request_spans = self._collect_customer_status_spans(
            text, _CUSTOMER_REQUEST_STATUS_PATTERNS
        )
        if request_spans:
            matched_intents.add(AssistantIntent.CUSTOMER_REQUEST_STATUS)
            customer_status_spans.extend(request_spans)

        order_ref_spans = self._collect_customer_status_spans(
            text, (_ORDER_REFERENCE_QUERY_PATTERN,)
        )
        if order_ref_spans:
            customer_status_spans.extend(order_ref_spans)
            if not (payment_spans or refund_spans or request_spans):
                matched_intents.add(AssistantIntent.CUSTOMER_ORDER_QUERY)

        masked_text = self._mask_spans(text, customer_status_spans)

        if self._matches_knowledge(masked_text):
            matched_intents.add(AssistantIntent.KNOWLEDGE_QUERY)

        if self._matches_comparison(masked_text):
            matched_intents.add(AssistantIntent.PRODUCT_COMPARISON)

        has_recommendation = self._matches_recommendation(masked_text)
        if has_recommendation:
            matched_intents.add(AssistantIntent.PRODUCT_RECOMMENDATION)

        if self._matches_details(masked_text):
            matched_intents.add(AssistantIntent.PRODUCT_DETAILS)

        if self._matches_search(masked_text, has_recommendation=has_recommendation):
            matched_intents.add(AssistantIntent.PRODUCT_SEARCH)

        if len(matched_intents) == 1:
            return next(iter(matched_intents))

        return AssistantIntent.UNKNOWN

    def classify_intent(self, message: str | None) -> AssistantIntent:
        """Classify a customer message using classify()."""
        return self.classify(message)

    @staticmethod
    def _collect_customer_status_spans(
        text: str, patterns: tuple[re.Pattern[str], ...]
    ) -> list[tuple[int, int]]:
        """Collect matched customer-status spans, skipping how-to questions."""
        spans: list[tuple[int, int]] = []
        for pattern in patterns:
            for match in pattern.finditer(text):
                if _HOWTO_PREFIX_PATTERN.search(text[: match.start()]) is not None:
                    continue
                spans.append((match.start(), match.end()))
        return spans

    @staticmethod
    def _mask_spans(text: str, spans: list[tuple[int, int]]) -> str:
        """Replace matched customer-status spans with spaces to preserve unrelated clauses."""
        if not spans:
            return text
        chars = list(text)
        for start, end in spans:
            for idx in range(start, end):
                chars[idx] = " "
        return "".join(chars)

    @staticmethod
    def _matches_knowledge(text: str) -> bool:
        """Return True if the message raises a LEASYT policy or FAQ query."""
        if text.strip() in {"refund status", "my cancellation request"}:
            return False

        return any(
            pattern.search(text) is not None for pattern in _KNOWLEDGE_PATTERNS
        ) or any(
            pattern.search(text) is not None for pattern in _HOWTO_KNOWLEDGE_PATTERNS
        )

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


def classify_unsupported_action(message: str | None) -> UnsupportedActionType | None:
    """Classify an unsupported mutating action request using the default IntentClassifier."""
    return _DEFAULT_CLASSIFIER.classify_unsupported_action(message)


def is_capability_query(message: str | None) -> bool:
    """Check whether a message asks about Jinjurli's supported or unsupported actions."""
    return _DEFAULT_CLASSIFIER.is_capability_query(message)