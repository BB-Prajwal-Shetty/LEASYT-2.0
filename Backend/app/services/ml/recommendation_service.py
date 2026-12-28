from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum
import math
from typing import Any, Iterable, Mapping, Optional, Union

from app.services.ml.similarity_engine import (
    ProductProfile,
    SimilarityEngine,
    is_valid_product_id,
)


class RecommendationMode(str, Enum):
    """Supported content-based rental recommendation modes."""

    SIMILAR = "similar"
    RELATED = "related"
    ALTERNATIVE = "alternative"


@dataclass(frozen=True)
class RecommendationCandidate:
    """Product metadata paired with rental pricing and availability state."""

    profile: ProductProfile
    daily_price: Optional[Decimal]
    available_quantity: Optional[int]
    is_active: bool = True


@dataclass(frozen=True)
class ProductRecommendation:
    """Ranked recommendation item with similarity score, mode, and factual reasons."""

    profile: ProductProfile
    similarity_score: float
    mode: RecommendationMode
    reasons: tuple[str, ...] = ()


def _normalize_category(category_name: Optional[str]) -> str:
    if not isinstance(category_name, str):
        return ""
    return category_name.strip().lower()


def _is_valid_available_quantity(quantity: Any) -> bool:
    return isinstance(quantity, int) and not isinstance(quantity, bool) and quantity > 0


def _is_valid_price(price: Any) -> bool:
    return isinstance(price, Decimal) and price.is_finite() and price > Decimal("0")


def _parse_max_price_diff_pct(
    max_price_diff_pct: Optional[Union[int, float, Decimal]],
) -> Optional[Decimal]:
    if max_price_diff_pct is None:
        return None
    if isinstance(max_price_diff_pct, bool) or not isinstance(
        max_price_diff_pct, (int, float, Decimal)
    ):
        raise ValueError("max_price_diff_pct must be a finite non-negative number or None.")

    try:
        parsed = (
            max_price_diff_pct
            if isinstance(max_price_diff_pct, Decimal)
            else Decimal(str(max_price_diff_pct))
        )
    except InvalidOperation as exc:
        raise ValueError("max_price_diff_pct must be a valid finite number.") from exc

    if not parsed.is_finite() or parsed < Decimal("0"):
        raise ValueError("max_price_diff_pct must be a finite non-negative number or None.")
    return parsed


def _validate_inputs(
    mode: RecommendationMode,
    top_k: Optional[int],
    min_similarity: Optional[float],
    max_price_diff_pct: Optional[Union[int, float, Decimal]],
    catalogue: Iterable[RecommendationCandidate],
) -> Optional[Decimal]:
    if not isinstance(mode, RecommendationMode):
        raise ValueError("mode must be a valid RecommendationMode.")

    if top_k is not None:
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError("top_k must be a positive integer or None.")

    if min_similarity is not None:
        if (
            isinstance(min_similarity, bool)
            or not isinstance(min_similarity, (int, float))
            or not math.isfinite(min_similarity)
            or min_similarity < 0.0
            or min_similarity > 1.0
        ):
            raise ValueError("min_similarity must be a finite float between 0.0 and 1.0.")

    if catalogue is None or isinstance(catalogue, (str, bytes, Mapping)):
        raise TypeError("catalogue must be an iterable of RecommendationCandidate instances.")

    return _parse_max_price_diff_pct(max_price_diff_pct)


class RecommendationService:
    """Content-based rental recommendation service supporting similar, related, and alternative modes."""

    DEFAULT_RELATED_MIN_SIMILARITY: float = 0.05
    DEFAULT_SIMILAR_MIN_SIMILARITY: float = 0.05

    def __init__(self, similarity_engine: Optional[SimilarityEngine] = None) -> None:
        if similarity_engine is not None and not isinstance(similarity_engine, SimilarityEngine):
            raise TypeError("similarity_engine must be a SimilarityEngine instance or None.")
        self._similarity_engine = similarity_engine or SimilarityEngine()

    def recommend(
        self,
        source: Optional[RecommendationCandidate],
        catalogue: Iterable[RecommendationCandidate],
        mode: RecommendationMode = RecommendationMode.SIMILAR,
        *,
        top_k: Optional[int] = None,
        min_similarity: Optional[float] = None,
        max_price_diff_pct: Optional[Union[int, float, Decimal]] = None,
    ) -> list[ProductRecommendation]:
        """Generate deterministic product recommendations for the requested mode."""
        max_pct_limit = _validate_inputs(
            mode=mode,
            top_k=top_k,
            min_similarity=min_similarity,
            max_price_diff_pct=max_price_diff_pct,
            catalogue=catalogue,
        )

        if source is None:
            return []
        if not isinstance(source, RecommendationCandidate):
            raise TypeError("source must be a RecommendationCandidate instance or None.")
        if not isinstance(source.profile, ProductProfile):
            raise TypeError("source.profile must be a ProductProfile instance.")

        deduplicated = self._collect_unique_candidates(
            source_product_id=source.profile.product_id,
            catalogue=catalogue,
        )
        if not is_valid_product_id(source.profile.product_id) or not deduplicated:
            return []

        source_category = _normalize_category(source.profile.category_name)
        if mode == RecommendationMode.ALTERNATIVE:
            if not source_category or not _is_valid_price(source.daily_price):
                return []

        if mode == RecommendationMode.SIMILAR and not source_category:
            return []

        eligible_candidates = self._filter_eligible_candidates(
            candidates=deduplicated,
            mode=mode,
            source_category=source_category,
            source_price=source.daily_price,
            max_pct_limit=max_pct_limit,
        )
        if not eligible_candidates:
            return []

        scores_by_id = self._score_candidates(source.profile, eligible_candidates)
        effective_min_similarity = self._resolve_min_similarity(mode, min_similarity)

        scored_items: list[tuple[tuple[Any, ...], ProductRecommendation]] = []
        for candidate in eligible_candidates:
            product_id = candidate.profile.product_id
            score = scores_by_id.get(product_id, 0.0)
            if score <= 0.0 or score < effective_min_similarity:
                continue

            recommendation = self._build_recommendation(
                mode=mode,
                source_category=source_category,
                source_price=source.daily_price,
                candidate=candidate,
                score=score,
            )
            sort_key = self._sort_key(mode, source.daily_price, candidate, score)
            scored_items.append((sort_key, recommendation))

        scored_items.sort(key=lambda item: item[0])
        recommendations = [item[1] for item in scored_items]
        if top_k is not None:
            return recommendations[:top_k]
        return recommendations

    def _collect_unique_candidates(
        self,
        source_product_id: Any,
        catalogue: Iterable[RecommendationCandidate],
    ) -> list[RecommendationCandidate]:
        candidates_by_id: dict[str, RecommendationCandidate] = {}
        duplicate_ids: set[str] = set()

        for candidate in catalogue:
            if not isinstance(candidate, RecommendationCandidate):
                raise TypeError("Each catalogue entry must be a RecommendationCandidate instance.")
            if not isinstance(candidate.profile, ProductProfile):
                raise TypeError("Each candidate profile must be a ProductProfile instance.")

            product_id = candidate.profile.product_id

            if not is_valid_product_id(product_id):
                continue

            if product_id == source_product_id:
                continue

            if product_id in candidates_by_id:
                duplicate_ids.add(product_id)
            else:
                candidates_by_id[product_id] = candidate

        return [
            candidate
            for product_id, candidate in candidates_by_id.items()
            if product_id not in duplicate_ids
        ]

    def _filter_eligible_candidates(
        self,
        candidates: list[RecommendationCandidate],
        mode: RecommendationMode,
        source_category: str,
        source_price: Optional[Decimal],
        max_pct_limit: Optional[Decimal],
    ) -> list[RecommendationCandidate]:
        eligible: list[RecommendationCandidate] = []
        for candidate in candidates:
            if candidate.is_active is not True:
                continue
            if not _is_valid_available_quantity(candidate.available_quantity):
                continue

            candidate_category = _normalize_category(candidate.profile.category_name)
            if mode == RecommendationMode.SIMILAR:
                if source_category and candidate_category != source_category:
                    continue
            elif mode == RecommendationMode.ALTERNATIVE:
                if candidate_category != source_category:
                    continue
                if not _is_valid_price(candidate.daily_price):
                    continue
                if max_pct_limit is not None and source_price is not None and candidate.daily_price is not None:
                    pct_diff = (abs(candidate.daily_price - source_price) / source_price) * Decimal("100")
                    if pct_diff > max_pct_limit:
                        continue

            eligible.append(candidate)
        return eligible

    def _score_candidates(
        self,
        source_profile: ProductProfile,
        candidates: list[RecommendationCandidate],
    ) -> dict[str, float]:
        corpus = [source_profile, *(candidate.profile for candidate in candidates)]
        similarity_results = self._similarity_engine.rank_similar(
            source_profile.product_id,
            corpus,
            top_k=None,
            min_score=0.0,
        )
        return {result.product_id: result.score for result in similarity_results}

    def _resolve_min_similarity(
        self,
        mode: RecommendationMode,
        min_similarity: Optional[float],
    ) -> float:
        if min_similarity is not None:
            return float(min_similarity)
        if mode == RecommendationMode.RELATED:
            return self.DEFAULT_RELATED_MIN_SIMILARITY
        if mode == RecommendationMode.SIMILAR:
            return self.DEFAULT_SIMILAR_MIN_SIMILARITY
        return 0.0

    def _sort_key(
        self,
        mode: RecommendationMode,
        source_price: Optional[Decimal],
        candidate: RecommendationCandidate,
        score: float,
    ) -> tuple[Any, ...]:
        product_id = candidate.profile.product_id
        if mode == RecommendationMode.ALTERNATIVE and source_price is not None and candidate.daily_price is not None:
            price_diff = abs(candidate.daily_price - source_price)
            return (price_diff, -score, product_id)
        return (-score, product_id)

    def _build_recommendation(
        self,
        mode: RecommendationMode,
        source_category: str,
        source_price: Optional[Decimal],
        candidate: RecommendationCandidate,
        score: float,
    ) -> ProductRecommendation:
        reasons: list[str] = []
        candidate_category = _normalize_category(candidate.profile.category_name)

        if mode == RecommendationMode.SIMILAR:
            if source_category and candidate_category == source_category:
                reasons.append("Same category")
            reasons.append("Similar product metadata")
        elif mode == RecommendationMode.RELATED:
            if source_category and candidate_category and candidate_category != source_category:
                reasons.append("Different category with shared product metadata")
            else:
                reasons.append("Shared product metadata")
        elif mode == RecommendationMode.ALTERNATIVE:
            reasons.append("Same category")
            if source_price is not None and candidate.daily_price is not None:
                pct_diff = (abs(candidate.daily_price - source_price) / source_price) * Decimal("100")
                reasons.append(f"Daily price difference: {pct_diff:.1f}%")
            reasons.append("Currently available")

        return ProductRecommendation(
            profile=candidate.profile,
            similarity_score=score,
            mode=mode,
            reasons=tuple(reasons),
        )