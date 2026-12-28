from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.product import Product
from app.schemas.product import (
    ProductListResponse,
    ProductRecommendationItemResponse,
    ProductRecommendationsResponse,
    ProductResponse,
    RecommendedProductAttributeResponse,
    RecommendedProductImageResponse,
    RecommendedProductResponse,
)
from app.services.ai.catalogue_service import CatalogueProduct, CatalogueService
from app.services.ml.recommendation_service import (
    RecommendationCandidate,
    RecommendationMode,
    RecommendationService,
)
from app.services.ml.similarity_engine import ProductProfile, is_valid_product_id
from app.services.product_service import (
    get_active_product_by_slug,
    list_active_products,
)

router = APIRouter(prefix="/products", tags=["Products"])


def get_recommendation_service() -> RecommendationService:
    """Provide the content-based ML product recommendation service."""
    return RecommendationService()


def _to_recommendation_candidate(product: CatalogueProduct) -> RecommendationCandidate:
    """Adapt a CatalogueProduct into a RecommendationCandidate for ML scoring."""
    attributes = {attr.name: attr.value for attr in product.attributes}
    return RecommendationCandidate(
        profile=ProductProfile(
            product_id=product.id,
            name=product.name,
            description=product.description,
            category_name=product.category_name,
            attributes=attributes or None,
        ),
        daily_price=product.daily_rental_price,
        available_quantity=product.available_quantity,
        is_active=True,
    )


def _to_recommended_product_response(
    product: CatalogueProduct,
) -> RecommendedProductResponse:
    """Map a CatalogueProduct to the public recommendation product response schema."""
    return RecommendedProductResponse(
        id=product.id,
        name=product.name,
        slug=product.slug,
        description=product.description,
        daily_rental_price=product.daily_rental_price,
        security_deposit=product.security_deposit,
        category_name=product.category_name,
        category_slug=product.category_slug,
        available_quantity=product.available_quantity,
        images=[
            RecommendedProductImageResponse.model_validate(image)
            for image in product.images
        ],
        attributes=[
            RecommendedProductAttributeResponse.model_validate(attr)
            for attr in product.attributes
        ],
    )


@router.get("", response_model=ProductListResponse)
def list_products(
    category_slug: str | None = Query(default=None),
    search: str | None = Query(default=None),
    featured: bool | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ProductListResponse:
    """Return a paginated, filtered list of active products in active categories."""
    items, total = list_active_products(
        db,
        category_slug=category_slug,
        search=search,
        featured=featured,
        skip=skip,
        limit=limit,
    )
    return ProductListResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{product_id}/recommendations",
    response_model=ProductRecommendationsResponse,
)
def get_product_recommendations(
    product_id: str,
    mode: RecommendationMode = Query(default=RecommendationMode.SIMILAR),
    limit: int = Query(default=8, ge=1, le=20),
    db: Session = Depends(get_db),
    recommendation_service: RecommendationService = Depends(get_recommendation_service),
) -> ProductRecommendationsResponse:
    """Return content-based product recommendations for an active product."""
    if not is_valid_product_id(product_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid product_id. Must be a canonical lowercase UUID.",
        )

    catalogue_service = CatalogueService(db)
    source_product = catalogue_service.get_product_by_id(product_id)
    if source_product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )

    active_products = catalogue_service.list_active_products()
    products_by_id = {product.id: product for product in active_products}
    source_candidate = _to_recommendation_candidate(source_product)
    candidate_pool = [_to_recommendation_candidate(product) for product in active_products]

    recommendations = recommendation_service.recommend(
        source=source_candidate,
        catalogue=candidate_pool,
        mode=mode,
        top_k=limit,
    )

    items = [
        ProductRecommendationItemResponse(
            product=_to_recommended_product_response(
                products_by_id[recommendation.profile.product_id]
            ),
            similarity_score=recommendation.similarity_score,
            mode=recommendation.mode,
            reasons=list(recommendation.reasons),
        )
        for recommendation in recommendations
        if recommendation.profile.product_id in products_by_id
    ]

    return ProductRecommendationsResponse(
        source_product_id=source_product.id,
        mode=mode,
        limit=limit,
        total=len(items),
        items=items,
    )


@router.get("/{slug}", response_model=ProductResponse)
def get_product(
    slug: str,
    db: Session = Depends(get_db),
) -> Product:
    """Return a single active product (in an active category) by its slug."""
    product = get_active_product_by_slug(db, slug)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )
    return product