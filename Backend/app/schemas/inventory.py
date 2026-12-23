from pydantic import BaseModel, ConfigDict, Field, field_validator


class AdminInventoryProductSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    sku: str
    is_active: bool


class AdminInventoryWarehouseSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    code: str
    is_active: bool


class AdminInventoryItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product: AdminInventoryProductSummary
    warehouse: AdminInventoryWarehouseSummary
    total_quantity: int
    reserved_quantity: int
    available_quantity: int


class AdminInventoryListResponse(BaseModel):
    items: list[AdminInventoryItemResponse]
    total: int
    skip: int
    limit: int


class AdminInventoryCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(..., min_length=1)
    warehouse_id: str = Field(..., min_length=1)
    total_quantity: int = Field(..., ge=0)

    @field_validator("product_id", "warehouse_id")
    @classmethod
    def _validate_non_empty_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Value must not be empty or whitespace")
        return stripped


class AdminInventoryUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_quantity: int = Field(..., ge=0)