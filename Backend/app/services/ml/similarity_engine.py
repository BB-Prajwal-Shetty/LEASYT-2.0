from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any, Iterable, Mapping, Optional, Sequence, Union
import unicodedata
import uuid

import numpy as np


DEFAULT_STOP_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "being",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "he",
        "her",
        "hers",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "me",
        "more",
        "most",
        "my",
        "no",
        "nor",
        "not",
        "of",
        "on",
        "or",
        "other",
        "our",
        "ours",
        "out",
        "over",
        "own",
        "same",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
    }
)

_TOKEN_SEPARATOR_RE = re.compile(r"[_\W]+")


@dataclass(frozen=True)
class ProductProfile:
    """Immutable product metadata used as input to the similarity engine."""

    product_id: str
    name: str
    description: Optional[str] = None
    category_name: Optional[str] = None
    attributes: Optional[Mapping[str, Any]] = None

    def __post_init__(self) -> None:
        if self.attributes is not None and not isinstance(self.attributes, Mapping):
            raise TypeError("attributes must be a mapping or None.")


@dataclass(frozen=True)
class SimilarityResult:
    """Ranked similarity output for a candidate product."""

    product_id: str
    score: float


def is_valid_product_id(product_id: Any) -> bool:
    """Return True when product_id is a canonical lowercase 36-character UUID string."""
    if not isinstance(product_id, str) or not product_id:
        return False
    try:
        parsed = uuid.UUID(product_id)
    except (ValueError, AttributeError, TypeError):
        return False
    return str(parsed) == product_id


def tokenize_text(
    text: Optional[str],
    stop_words: frozenset[str] = DEFAULT_STOP_WORDS,
) -> list[str]:
    """Normalize text to lowercase, strip punctuation, tokenize, and remove stop words."""
    if text is None:
        return []
    if not isinstance(text, str):
        raise TypeError("text must be a string or None.")

    normalized = unicodedata.normalize("NFKC", text).lower()
    cleaned = _TOKEN_SEPARATOR_RE.sub(" ", normalized).strip()
    if not cleaned:
        return []

    return [token for token in cleaned.split() if token not in stop_words]


def _collect_value_fragments(value: Any) -> list[str]:
    """Extract normalized text fragments from an attribute value."""
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, Mapping):
        nested: list[str] = []
        for nested_key, nested_value in value.items():
            nested.extend(_collect_key_value_fragments(str(nested_key).strip(), nested_value))
        return nested
    if isinstance(value, (list, tuple, set, frozenset)):
        items: list[str] = []
        for item in value:
            items.extend(_collect_value_fragments(item))
        return items

    text_value = str(value).strip()
    return [text_value] if text_value else []


def _collect_key_value_fragments(key: str, value: Any) -> list[str]:
    """Pair an attribute key with non-empty fragments from its value."""
    if value is None:
        return []
    if isinstance(value, bool):
        return [key] if (value and key) else []

    value_fragments = _collect_value_fragments(value)
    if not value_fragments:
        return []
    return [key, *value_fragments] if key else value_fragments


def build_product_text(product: ProductProfile) -> str:
    """Combine product name, category, description, and attributes into one text string."""
    if not isinstance(product, ProductProfile):
        raise TypeError("product must be a ProductProfile instance.")

    parts: list[str] = []
    for field in (product.name, product.category_name, product.description):
        if field is None:
            continue
        if not isinstance(field, str):
            raise TypeError("Product text fields must be strings or None.")
        stripped = field.strip()
        if stripped:
            parts.append(stripped)

    if product.attributes:
        for raw_key, raw_value in product.attributes.items():
            key = str(raw_key).strip()
            parts.extend(_collect_key_value_fragments(key, raw_value))

    return " ".join(parts)


def compute_tfidf_matrix(
    tokenized_documents: Sequence[Sequence[str]],
) -> tuple[np.ndarray, tuple[str, ...]]:
    """Compute a dense TF-IDF matrix using normalized TF and smoothed IDF."""
    doc_count = len(tokenized_documents)
    if doc_count == 0:
        return np.zeros((0, 0), dtype=np.float64), ()

    vocabulary = tuple(sorted({token for doc in tokenized_documents for token in doc}))
    term_count = len(vocabulary)
    if term_count == 0:
        return np.zeros((doc_count, 0), dtype=np.float64), ()

    vocab_index = {term: idx for idx, term in enumerate(vocabulary)}
    tf_matrix = np.zeros((doc_count, term_count), dtype=np.float64)
    doc_frequencies = np.zeros(term_count, dtype=np.float64)

    for doc_idx, tokens in enumerate(tokenized_documents):
        token_total = len(tokens)
        if token_total == 0:
            continue
        seen_in_doc: set[int] = set()
        for token in tokens:
            term_idx = vocab_index[token]
            tf_matrix[doc_idx, term_idx] += 1.0 / token_total
            seen_in_doc.add(term_idx)
        for term_idx in seen_in_doc:
            doc_frequencies[term_idx] += 1.0

    # Smooth IDF keeps weights positive even in single-document or all-document terms.
    idf = np.log((1.0 + doc_count) / (1.0 + doc_frequencies)) + 1.0
    tfidf_matrix = tf_matrix * idf
    return tfidf_matrix, vocabulary


def cosine_similarity(
    vector_a: Union[np.ndarray, Sequence[float]],
    vector_b: Union[np.ndarray, Sequence[float]],
) -> float:
    """Compute cosine similarity between two 1D vectors, returning 0.0 for empty or zero vectors."""
    arr_a = np.asarray(vector_a, dtype=np.float64)
    arr_b = np.asarray(vector_b, dtype=np.float64)

    if arr_a.ndim != 1 or arr_b.ndim != 1:
        raise ValueError("Input vectors must be one-dimensional.")
    if arr_a.shape != arr_b.shape:
        raise ValueError("Input vectors must have the same length.")
    if arr_a.size == 0:
        return 0.0
    if not np.all(np.isfinite(arr_a)) or not np.all(np.isfinite(arr_b)):
        raise ValueError("Input vectors must contain finite numeric values.")

    norm_a = float(np.linalg.norm(arr_a))
    norm_b = float(np.linalg.norm(arr_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0

    similarity = float(np.dot(arr_a, arr_b) / (norm_a * norm_b))
    return max(-1.0, min(1.0, similarity))


class SimilarityEngine:
    """Content-based product similarity engine using TF-IDF and cosine similarity."""

    def __init__(self, stop_words: Optional[Iterable[str]] = None) -> None:
        if stop_words is None:
            self._stop_words = DEFAULT_STOP_WORDS
        else:
            if isinstance(stop_words, (str, bytes)):
                raise TypeError("stop_words must be an iterable of strings, not a single string.")
            self._stop_words = frozenset(
                str(word).strip().lower() for word in stop_words if str(word).strip()
            )

    def rank_similar(
        self,
        source_product_id: str,
        catalogue: Iterable[ProductProfile],
        *,
        top_k: Optional[int] = None,
        min_score: float = 0.0,
    ) -> list[SimilarityResult]:
        """Rank catalogue products by content similarity to the source product."""
        if top_k is not None:
            if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
                raise ValueError("top_k must be a positive integer or None.")

        if (
            isinstance(min_score, bool)
            or not isinstance(min_score, (int, float))
            or not math.isfinite(min_score)
            or min_score < 0.0
            or min_score > 1.0
        ):
            raise ValueError("min_score must be a finite float between 0.0 and 1.0.")

        if catalogue is None or isinstance(catalogue, (str, bytes, Mapping)):
            raise TypeError("catalogue must be an iterable of ProductProfile instances.")

        deduplicated: list[ProductProfile] = []
        seen_ids: set[str] = set()
        for item in catalogue:
            if not isinstance(item, ProductProfile):
                raise TypeError("Each catalogue item must be a ProductProfile instance.")
            if not is_valid_product_id(item.product_id):
                continue
            if item.product_id in seen_ids:
                continue
            seen_ids.add(item.product_id)
            deduplicated.append(item)

        if not is_valid_product_id(source_product_id):
            return []
        if len(deduplicated) <= 1:
            return []

        source_index = next(
            (idx for idx, product in enumerate(deduplicated) if product.product_id == source_product_id),
            None,
        )
        if source_index is None:
            return []

        tokenized_docs = [
            tokenize_text(build_product_text(product), stop_words=self._stop_words)
            for product in deduplicated
        ]
        tfidf_matrix, _ = compute_tfidf_matrix(tokenized_docs)
        source_vector = tfidf_matrix[source_index]

        results: list[SimilarityResult] = []
        threshold = float(min_score)
        for idx, candidate in enumerate(deduplicated):
            if idx == source_index:
                continue
            raw_score = cosine_similarity(source_vector, tfidf_matrix[idx])
            bounded_score = max(0.0, min(1.0, raw_score))
            if bounded_score >= threshold:
                results.append(SimilarityResult(product_id=candidate.product_id, score=bounded_score))

        results.sort(key=lambda result: (-result.score, result.product_id))
        if top_k is not None:
            return results[:top_k]
        return results