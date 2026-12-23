from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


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