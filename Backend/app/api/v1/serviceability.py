from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.serviceability import ServiceabilityResponse
from app.services.serviceability_service import resolve_warehouse_by_postal_code

router = APIRouter(prefix="/serviceability", tags=["Serviceability"])


@router.get("/{postal_code}", response_model=ServiceabilityResponse)
def check_serviceability(
    postal_code: str = Path(
        ...,
        min_length=6,
        max_length=6,
        pattern=r"^[0-9]{6}$",
        description="Six-digit Indian postal PIN code.",
    ),
    db: Session = Depends(get_db),
) -> ServiceabilityResponse:
    """Check whether delivery service is available for a six-digit postal code."""
    warehouse = resolve_warehouse_by_postal_code(db, postal_code)
    if warehouse is None:
        return ServiceabilityResponse(
            postal_code=postal_code,
            serviceable=False,
            message="Delivery is not currently available for this postal code.",
        )

    return ServiceabilityResponse(
        postal_code=postal_code,
        serviceable=True,
        message="Delivery is available for this postal code.",
    )