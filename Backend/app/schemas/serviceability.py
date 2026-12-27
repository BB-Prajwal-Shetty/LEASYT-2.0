from pydantic import BaseModel


class ServiceabilityResponse(BaseModel):
    """Public response for postal-code delivery serviceability checks."""

    postal_code: str
    serviceable: bool
    message: str