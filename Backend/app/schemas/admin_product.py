from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.inventory import AdminInventoryWarehouseSummary
from app.schemas.product import (
    ProductAttributeResponse,
    ProductCategoryResponse,
    ProductImageResponse,
)


def _strip_non_empty(value: object, field_label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_label} must be a string.")
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_label} must not be empty or whitespace.")
    return stripped


class AdminProductImageInput(BaseModel):
    """Input schema for creating or replacing a product image."""

    model_config = ConfigDict(extra="forbid")

    image_url: str = Field(..., min_length=1, max_length=500)
    alt_text: str | None = Field(default=None, max_length=255)
    display_order: int = Field(default=0, ge=0)
    is_primary: bool = False

    @field_validator("image_url", mode="before")
    @classmethod
    def validate_image_url(cls, value: object) -> str:
        return _strip_non_empty(value, "image_url")

    @field_validator("alt_text", mode="before")
    @classmethod
    def normalize_alt_text(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("alt_text must be a string.")
        stripped = value.strip()
        return stripped or None


class AdminProductAttributeInput(BaseModel):
    """Input schema for creating or replacing a product attribute."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=100)
    value: str = Field(..., min_length=1, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value: object) -> str:
        return _strip_non_empty(value, "Attribute name").lower()

    @field_validator("value", mode="before")
    @classmethod
    def validate_value(cls, value: object) -> str:
        return _strip_non_empty(value, "Attribute value")


class AdminProductInventorySummary(BaseModel):
    """Read-only inventory summary nested inside admin product responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    warehouse: AdminInventoryWarehouseSummary
    total_quantity: int
    reserved_quantity: int
    available_quantity: int


class AdminProductResponse(BaseModel):
    """Admin representation of a rental product, including status, SKU, and inventory."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    sku: str
    description: str | None = None
    daily_rental_price: Decimal
    security_deposit: Decimal
    is_active: bool
    is_featured: bool
    created_at: datetime
    updated_at: datetime
    category: ProductCategoryResponse
    images: list[ProductImageResponse] = Field(default_factory=list)
    attributes: list[ProductAttributeResponse] = Field(default_factory=list)
    inventory_records: list[AdminProductInventorySummary] = Field(default_factory=list)

    @field_validator("daily_rental_price", "security_deposit", mode="after")
    @classmethod
    def preserve_two_decimal_places(cls, value: Decimal) -> Decimal:
        """Ensure monetary values always preserve two-decimal precision."""
        return value.quantize(Decimal("0.01"))


class AdminProductListResponse(BaseModel):
    """Paginated response envelope for admin product listings."""

    items: list[AdminProductResponse]
    total: int
    skip: int
    limit: int


class AdminProductCreateRequest(BaseModel):
    """Request schema for creating a new product (super_admin only)."""

    model_config = ConfigDict(extra="forbid")

    category_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=200)
    slug: str = Field(..., min_length=1, max_length=220)
    sku: str = Field(..., min_length=1, max_length=64)
    description: str | None = None
    daily_rental_price: Decimal = Field(..., ge=Decimal("0.00"), max_digits=10, decimal_places=2)
    security_deposit: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0.00"),
        max_digits=10,
        decimal_places=2,
    )
    is_active: bool = True
    is_featured: bool = False
    images: list[AdminProductImageInput] = Field(default_factory=list)
    attributes: list[AdminProductAttributeInput] = Field(default_factory=list)

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_category_id(cls, value: object) -> str:
        return _strip_non_empty(value, "category_id")

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value: object) -> str:
        return _strip_non_empty(value, "name")

    @field_validator("slug", mode="before")
    @classmethod
    def validate_slug(cls, value: object) -> str:
        return _strip_non_empty(value, "slug").lower()

    @field_validator("sku", mode="before")
    @classmethod
    def validate_sku(cls, value: object) -> str:
        return _strip_non_empty(value, "sku").upper()

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("description must be a string.")
        stripped = value.strip()
        return stripped or None

    @field_validator("attributes")
    @classmethod
    def validate_unique_attribute_names(
        cls,
        value: list[AdminProductAttributeInput],
    ) -> list[AdminProductAttributeInput]:
        seen: set[str] = set()
        for attr in value:
            if attr.name in seen:
                raise ValueError(f"Duplicate attribute name: '{attr.name}'.")
            seen.add(attr.name)
        return value


class AdminProductUpdateRequest(BaseModel):
    """Request schema for partially updating an existing product (super_admin only)."""

    model_config = ConfigDict(extra="forbid")

    category_id: str | None = Field(default=None, min_length=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    slug: str | None = Field(default=None, min_length=1, max_length=220)
    sku: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = None
    daily_rental_price: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=10,
        decimal_places=2,
    )
    security_deposit: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=10,
        decimal_places=2,
    )
    is_active: bool | None = None
    is_featured: bool | None = None
    images: list[AdminProductImageInput] | None = None
    attributes: list[AdminProductAttributeInput] | None = None

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_category_id(cls, value: object) -> str | None:
        if value is None:
            return None
        return _strip_non_empty(value, "category_id")

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value: object) -> str | None:
        if value is None:
            return None
        return _strip_non_empty(value, "name")

    @field_validator("slug", mode="before")
    @classmethod
    def validate_slug(cls, value: object) -> str | None:
        if value is None:
            return None
        return _strip_non_empty(value, "slug").lower()

    @field_validator("sku", mode="before")
    @classmethod
    def validate_sku(cls, value: object) -> str | None:
        if value is None:
            return None
        return _strip_non_empty(value, "sku").upper()

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("description must be a string.")
        stripped = value.strip()
        return stripped or None

    @field_validator("attributes")
    @classmethod
    def validate_unique_attribute_names(
        cls,
        value: list[AdminProductAttributeInput] | None,
    ) -> list[AdminProductAttributeInput] | None:
        if value is None:
            return None
        seen: set[str] = set()
        for attr in value:
            if attr.name in seen:
                raise ValueError(f"Duplicate attribute name: '{attr.name}'.")
            seen.add(attr.name)
        return value

    @model_validator(mode="after")
    def validate_non_empty_and_non_null_required_fields(
        self,
    ) -> "AdminProductUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for update.")

        non_nullable_fields = {
            "category_id",
            "name",
            "slug",
            "sku",
            "daily_rental_price",
            "security_deposit",
            "is_active",
            "is_featured",
            "images",
            "attributes",
        }
        for field_name in self.model_fields_set & non_nullable_fields:
            if getattr(self, field_name) is None:
                raise ValueError(f"Field '{field_name}' cannot be null.")
        return self


class AdminProductStatusUpdateRequest(BaseModel):
    """Request schema for activating or deactivating a product."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool