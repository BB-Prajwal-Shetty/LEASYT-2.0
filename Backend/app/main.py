import logging

from fastapi import Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from app.api.v1.admin_customers import router as admin_customers_router
from app.api.v1.admin_orders import router as admin_orders_router
from app.api.v1.admin_notifications import router as admin_notifications_router
from app.api.v1.products import router as products_router
from app.api.v1.serviceability import router as serviceability_router
from app.api.v1.admin_products import router as admin_products_router
from app.api.v1.requests import router as requests_router
from app.api.v1.admin_settings import router as admin_settings_router
from app.api.v1.admin_dashboard import router as admin_dashboard_router
from app.api.v1.admin_forecasting import router as admin_forecasting_router
from app.api.v1.admin_pricing import router as admin_pricing_router
from app.api.v1.admin_requests import router as admin_requests_router
from app.api.v1.admin_auth import router as admin_auth_router
from app.api.v1.admin_inventory import router as admin_inventory_router
from app.api.v1.assistant import router as assistant_router
from app.api.v1.auth import router as auth_router
from app.api.v1.cart import router as cart_router
from app.api.v1.addresses import router as addresses_router
from app.api.v1.categories import router as categories_router
from app.api.v1.orders import router as orders_router
from app.core.config import get_settings
from app.database.connection import get_db

logger = logging.getLogger(__name__)
settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["Strict-Transport-Security"] = "max-age=31536000"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(admin_auth_router, prefix="/api/v1")
app.include_router(admin_inventory_router, prefix="/api/v1")
app.include_router(admin_products_router, prefix="/api/v1")
app.include_router(requests_router, prefix="/api/v1")
app.include_router(admin_requests_router, prefix="/api/v1")
app.include_router(cart_router, prefix="/api/v1")
app.include_router(products_router, prefix="/api/v1")
app.include_router(serviceability_router, prefix="/api/v1")
app.include_router(admin_settings_router, prefix="/api/v1")
app.include_router(admin_orders_router, prefix="/api/v1")
app.include_router(admin_notifications_router, prefix="/api/v1")
app.include_router(admin_dashboard_router, prefix="/api/v1")
app.include_router(admin_forecasting_router, prefix="/api/v1")
app.include_router(admin_pricing_router, prefix="/api/v1")
app.include_router(admin_customers_router, prefix="/api/v1")
app.include_router(addresses_router, prefix="/api/v1")
app.include_router(categories_router, prefix="/api/v1")
app.include_router(orders_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "version": settings.APP_VERSION,
    }


@app.get("/api/v1/health/db", tags=["Health"])
def database_health_check(db: Session = Depends(get_db)) -> JSONResponse:
    try:
        db.execute(text("SELECT 1"))
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "ok",
                "database": "connected",
            },
        )
    except SQLAlchemyError:
        logger.warning("Database health check failed.")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "error",
                "database": "disconnected",
                "detail": "Database connection is unavailable.",
            },
        )
