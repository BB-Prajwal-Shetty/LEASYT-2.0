from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.ml.recommendation_service import RecommendationMode


class ProductCategoryResponse(BaseModel):
    """Minimal public category summary nested inside product responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str


class ProductImageResponse(BaseModel):
    """Public representation of a product image."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    image_url: str
    alt_text: str | None = None
    display_order: int
    is_primary: bool


class ProductAttributeResponse(BaseModel):
    """Public representation of a product attribute."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    value: str


class ProductResponse(BaseModel):
    """Public representation of an active rental product."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    description: str | None = None
    daily_rental_price: Decimal
    security_deposit: Decimal
    is_featured: bool
    category: ProductCategoryResponse
    images: list[ProductImageResponse] = Field(default_factory=list)
    attributes: list[ProductAttributeResponse] = Field(default_factory=list)

    @field_validator("daily_rental_price", "security_deposit", mode="after")
    @classmethod
    def preserve_two_decimal_places(cls, value: Decimal) -> Decimal:
        """Ensure monetary values always preserve two-decimal precision."""
        return value.quantize(Decimal("0.01"))


class ProductListResponse(BaseModel):
    """Paginated response envelope for public product listings."""

    items: list[ProductResponse]
    total: int
    skip: int
    limit: int


class RecommendedProductImageResponse(BaseModel):
    """Customer-safe image summary for a recommended product."""

    model_config = ConfigDict(from_attributes=True)

    image_url: str
    alt_text: str | None = None
    display_order: int
    is_primary: bool


class RecommendedProductAttributeResponse(BaseModel):
    """Customer-safe attribute summary for a recommended product."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    value: str


class RecommendedProductResponse(BaseModel):
    """Customer-safe public product payload for ML product recommendations."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    description: str | None = None
    daily_rental_price: Decimal
    security_deposit: Decimal
    category_name: str
    category_slug: str
    available_quantity: int
    images: list[RecommendedProductImageResponse] = Field(default_factory=list)
    attributes: list[RecommendedProductAttributeResponse] = Field(default_factory=list)

    @field_validator("daily_rental_price", "security_deposit", mode="after")
    @classmethod
    def preserve_two_decimal_places(cls, value: Decimal) -> Decimal:
        """Ensure monetary values always preserve two-decimal precision."""
        return value.quantize(Decimal("0.01"))


class ProductRecommendationItemResponse(BaseModel):
    """Single ranked product recommendation with score and factual reasons."""

    product: RecommendedProductResponse
    similarity_score: float
    mode: RecommendationMode
    reasons: list[str] = Field(default_factory=list)


class ProductRecommendationsResponse(BaseModel):
    """Response envelope for content-based product recommendations."""

    source_product_id: str
    mode: RecommendationMode
    limit: int
    total: int
    items: list[ProductRecommendationItemResponse] = Field(default_factory=list)