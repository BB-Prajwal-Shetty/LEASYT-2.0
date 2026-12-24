from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.admin_auth import require_admin_roles
from app.database.connection import get_db
from app.schemas.admin_dashboard import AdminDashboardResponse
from app.services.admin_dashboard_service import get_admin_dashboard

router = APIRouter(prefix="/admin/dashboard", tags=["Admin Dashboard"])

_require_dashboard_role = require_admin_roles("super_admin")


@router.get(
    "",
    response_model=AdminDashboardResponse,
    dependencies=[Depends(_require_dashboard_role)],
)
def read_admin_dashboard(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AdminDashboardResponse:
    """Return read-only super_admin dashboard statistics and analytics."""
    return get_admin_dashboard(
        db=db,
        start_date=start_date,
        end_date=end_date,
    )