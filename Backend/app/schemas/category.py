from pydantic import BaseModel, ConfigDict


class CategoryResponse(BaseModel):
    """Public representation of an active rental category."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    description: str | None = None
    image_url: str | None = None