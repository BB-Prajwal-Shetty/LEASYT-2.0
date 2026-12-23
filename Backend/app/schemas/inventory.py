from pydantic import BaseModel, ConfigDict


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