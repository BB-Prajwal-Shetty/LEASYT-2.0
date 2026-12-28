from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core import security
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models import (
    Category,
    Inventory,
    InventoryReservation,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Product,
    ReservationStatus,
    User,
    Warehouse,
)
from app.models.admin import AdminRole, AdminUser
from app.schemas.forecasting import (
    ForecastInterval,
    ForecastMethod,
    ForecastStatus,
    InventoryPlanningSignal,
    ProductDemandForecast,
)
from app.schemas.pricing_insights import (
    PricingInsightConfig,
    PricingInsightType,
)
from app.services.ml.demand_aggregation import (
    ForecastTargetNotFoundError,
    ForecastValidationError,
)
from app.services.ml.pricing_insights import (
    PricingInsightsEngine,
    PricingInsightsService,
)

ADMIN_PRICING_PREFIX = "/api/v1/admin/pricing-insights"
TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-pricing-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
DEFAULT_ADMIN_PASSWORD = "AdminStrongPassword123!"
DEFAULT_CUSTOMER_PASSWORD = "CustomerStrongPassword123!"
DEFAULT_PAYMENT_METHOD = next(iter(PaymentMethod))

AS_OF_DATE = date(2026, 6, 30)
PRODUCT_UUID = "00000000-0000-4000-8000-000000000010"
CATEGORY_UUID = "00000000-0000-4000-8000-000000000020"
MISSING_UUID = "00000000-0000-4000-8000-000000000999"


@pytest.fixture(autouse=True)
def override_jwt_settings(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    settings = SimpleNamespace(
        JWT_SECRET_KEY=TEST_JWT_SECRET,
        JWT_ALGORITHM=TEST_JWT_ALGORITHM,
        ACCESS_TOKEN_EXPIRE_MINUTES=TEST_ACCESS_TOKEN_EXPIRE_MINUTES,
    )
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    return settings


@pytest.fixture()
def test_engine() -> Generator[Engine, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session_factory(test_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def db_session(db_session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session_factory: sessionmaker[Session]) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous


@pytest.fixture()
def engine() -> PricingInsightsEngine:
    return PricingInsightsEngine()


@pytest.fixture()
def service() -> PricingInsightsService:
    return PricingInsightsService()


def _build_forecast_stub(
    *,
    status: ForecastStatus = ForecastStatus.OK,
    total_predicted_demand: float | None = 5.0,
    total_units_demanded: int = 12,
    total_orders: int = 6,
    insufficiency_reason: str | None = None,
) -> ProductDemandForecast:
    is_ok = status == ForecastStatus.OK
    return ProductDemandForecast(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        as_of_date=AS_OF_DATE,
        history_start_date=AS_OF_DATE - timedelta(days=27),
        history_end_date=AS_OF_DATE,
        interval=ForecastInterval.DAILY,
        horizon_periods=7,
        status=status,
        method=ForecastMethod.SEASONAL_NAIVE_WEEKLY if is_ok else ForecastMethod.INSUFFICIENT_DATA,
        is_sufficient_data=is_ok,
        insufficiency_reason=insufficiency_reason,
        history_periods=28,
        non_zero_periods=6 if is_ok else 1,
        total_units_demanded=total_units_demanded,
        total_orders=total_orders,
        historical_mean_per_period=round(total_units_demanded / 28, 4),
        total_predicted_demand=total_predicted_demand if is_ok else None,
        average_predicted_demand_per_period=(
            round(total_predicted_demand / 7, 4)
            if (is_ok and total_predicted_demand is not None)
            else None
        ),
        current_available_stock=4,
        planning_signal=InventoryPlanningSignal.SUFFICIENT_CURRENT_STOCK,
        historical_series=[],
        forecast_periods=[],
    )


def _create_role(db_session: Session, name: str) -> AdminRole:
    role = db_session.scalar(select(AdminRole).where(AdminRole.name == name))
    if role is not None:
        return role
    role = AdminRole(name=name)
    db_session.add(role)
    db_session.commit()
    db_session.refresh(role)
    return role


def _auth_headers_for_admin(
    client: TestClient,
    db_session: Session,
    *,
    email: str,
    role_names: list[str],
) -> dict[str, str]:
    roles = [_create_role(db_session, name) for name in role_names]
    admin = AdminUser(
        full_name="Priya Nair",
        email=email,
        password_hash=security.hash_password(DEFAULT_ADMIN_PASSWORD),
        is_active=True,
        roles=roles,
    )
    db_session.add(admin)
    db_session.commit()
    login = client.post(
        "/api/v1/admin/auth/login",
        json={"email": email, "password": DEFAULT_ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _register_customer_headers(
    client: TestClient,
    db_session: Session,
    *,
    email: str = "customer.pricing@leasyt.example",
) -> tuple[dict[str, str], User]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Aarav Sharma",
            "email": email,
            "password": DEFAULT_CUSTOMER_PASSWORD,
        },
    )
    assert reg.status_code in (200, 201)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEFAULT_CUSTOMER_PASSWORD},
    )
    assert login.status_code == 200
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user


def _create_category(db_session: Session, *, name: str = "Gadgets", slug: str = "gadgets") -> Category:
    category = Category(name=name, slug=slug, is_active=True)
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def _create_product(
    db_session: Session,
    *,
    category: Category,
    name: str = "Sony FX3 Camera",
    slug: str = "sony-fx3-camera",
    sku: str = "GAD-FX3-01",
    daily_rental_price: Decimal = Decimal("500.00"),
) -> Product:
    product = Product(
        category_id=category.id,
        name=name,
        slug=slug,
        sku=sku,
        daily_rental_price=daily_rental_price,
        security_deposit=Decimal("2000.00"),
        is_active=True,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _create_warehouse_inventory(
    db_session: Session,
    *,
    product: Product,
    total_quantity: int,
    reserved_quantity: int = 0,
    code: str = "BLR-HUB-1",
    is_active: bool = True,
) -> Inventory:
    warehouse = Warehouse(
        name=f"Hub {code}",
        code=code,
        address="100 Feet Road",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        is_active=is_active,
    )
    db_session.add(warehouse)
    db_session.flush()
    inventory = Inventory(
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=total_quantity,
        reserved_quantity=reserved_quantity,
    )
    db_session.add(inventory)
    db_session.commit()
    db_session.refresh(inventory)
    return inventory


def _seed_order_history(
    db_session: Session,
    *,
    user: User,
    product: Product,
    days_ago_and_qty: list[tuple[int, int]],
    prefix: str = "ORD-PRC",
) -> tuple[Order, OrderItem]:
    last_order: Order | None = None
    last_item: OrderItem | None = None
    for idx, (days_ago, qty) in enumerate(days_ago_and_qty, start=1):
        start_day = AS_OF_DATE - timedelta(days=days_ago)
        order = Order(
            order_reference=f"{prefix}-{idx:03d}",
            user_id=user.id,
            status=OrderStatus.DELIVERED,
            payment_method=DEFAULT_PAYMENT_METHOD,
            rental_subtotal=product.daily_rental_price * qty,
            estimated_total=product.daily_rental_price * qty,
        )
        db_session.add(order)
        db_session.flush()
        item = OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_name_snapshot=product.name,
            product_sku_snapshot=product.sku,
            category_name_snapshot=product.category.name,
            daily_rental_price_snapshot=product.daily_rental_price,
            security_deposit_snapshot=product.security_deposit,
            rental_start_date=start_day,
            rental_duration_days=2,
            rental_end_date=start_day + timedelta(days=1),
            quantity=qty,
        )
        db_session.add(item)
        last_order = order
        last_item = item
    db_session.commit()
    assert last_order is not None and last_item is not None
    return last_order, last_item


# --- Pure Engine Tests ---


def test_engine_upward_downward_and_maintain_insights(engine: PricingInsightsEngine) -> None:
    config = PricingInsightConfig()

    upward = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        current_daily_price=Decimal("500.00"),
        current_available_stock=4,
        forecast=_build_forecast_stub(total_predicted_demand=6.0),
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert upward.insight == PricingInsightType.PRICE_REVIEW_UPWARD
    assert upward.suggested_daily_price == Decimal("550.00")
    assert upward.suggested_change_pct == Decimal("10.00")
    assert upward.demand_to_stock_ratio == Decimal("1.50")
    assert upward.is_advisory_only is True
    assert upward.price_modified is False
    assert any(f.factor == "demand_to_stock_utilization" for f in upward.influencing_factors)

    downward = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        current_daily_price=Decimal("500.00"),
        current_available_stock=20,
        forecast=_build_forecast_stub(total_predicted_demand=3.0),
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert downward.insight == PricingInsightType.PRICE_REVIEW_DOWNWARD
    assert downward.suggested_daily_price == Decimal("450.00")
    assert downward.suggested_change_pct == Decimal("-10.00")
    assert downward.demand_to_stock_ratio == Decimal("0.15")

    maintain = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        current_daily_price=Decimal("500.00"),
        current_available_stock=10,
        forecast=_build_forecast_stub(total_predicted_demand=5.0),
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert maintain.insight == PricingInsightType.PRICE_MAINTAIN
    assert maintain.suggested_daily_price == Decimal("500.00")
    assert maintain.suggested_change_pct == Decimal("0.00")
    assert maintain.demand_to_stock_ratio == Decimal("0.50")


def test_engine_handles_zero_stock_vs_missing_stock_and_insufficient_forecast(
    engine: PricingInsightsEngine,
) -> None:
    config = PricingInsightConfig()

    zero_stock_high_demand = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        current_daily_price=Decimal("300.00"),
        current_available_stock=0,
        forecast=_build_forecast_stub(total_predicted_demand=4.0),
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert zero_stock_high_demand.insight == PricingInsightType.PRICE_REVIEW_UPWARD
    assert zero_stock_high_demand.suggested_daily_price == Decimal("330.00")
    assert zero_stock_high_demand.demand_to_stock_ratio is None

    zero_stock_low_demand = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        current_daily_price=Decimal("300.00"),
        current_available_stock=0,
        forecast=_build_forecast_stub(total_predicted_demand=1.5),
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert zero_stock_low_demand.insight == PricingInsightType.PRICE_MAINTAIN
    assert zero_stock_low_demand.suggested_daily_price == Decimal("300.00")

    missing_stock = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        current_daily_price=Decimal("300.00"),
        current_available_stock=None,
        forecast=_build_forecast_stub(total_predicted_demand=5.0),
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert missing_stock.insight == PricingInsightType.INSUFFICIENT_DATA
    assert missing_stock.suggested_daily_price is None

    missing_forecast = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        current_daily_price=Decimal("300.00"),
        current_available_stock=5,
        forecast=None,
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert missing_forecast.insight == PricingInsightType.INSUFFICIENT_DATA
    assert missing_forecast.suggested_daily_price is None

    insufficient_forecast = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Sony Alpha A7 IV",
        category_id=CATEGORY_UUID,
        category_name="Gadgets",
        is_active=True,
        current_daily_price=Decimal("300.00"),
        current_available_stock=5,
        forecast=_build_forecast_stub(
            status=ForecastStatus.INSUFFICIENT_DATA,
            total_predicted_demand=None,
            total_units_demanded=0,
            total_orders=0,
            insufficiency_reason="No qualifying historical rental demand found.",
        ),
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert insufficient_forecast.insight == PricingInsightType.INSUFFICIENT_DATA
    assert insufficient_forecast.suggested_daily_price is None


def test_engine_handles_invalid_prices_and_respects_caps_and_precision(
    engine: PricingInsightsEngine,
) -> None:
    config = PricingInsightConfig(
        downward_adjustment_pct=Decimal("20.00"),
        max_downward_adjustment_pct=Decimal("20.00"),
        min_suggested_price=Decimal("1.00"),
    )

    for bad_price in (None, Decimal("0.00"), Decimal("-10.00"), Decimal("NaN")):
        res = engine.analyze_product(
            product_id=PRODUCT_UUID,
            product_name="Sony Alpha A7 IV",
            category_id=CATEGORY_UUID,
            category_name="Gadgets",
            is_active=True,
            current_daily_price=bad_price,
            current_available_stock=5,
            forecast=_build_forecast_stub(total_predicted_demand=5.0),
            as_of_date=AS_OF_DATE,
            config=config,
        )
        assert res.insight == PricingInsightType.INSUFFICIENT_DATA
        assert res.suggested_daily_price is None

    # Floor & non-negativity with two-decimal precision
    low_price_down = engine.analyze_product(
        product_id=PRODUCT_UUID,
        product_name="Budget Book",
        category_id=CATEGORY_UUID,
        category_name="Books",
        is_active=True,
        current_daily_price=Decimal("1.10"),
        current_available_stock=10,
        forecast=_build_forecast_stub(total_predicted_demand=1.0),
        as_of_date=AS_OF_DATE,
        config=config,
    )
    assert low_price_down.insight == PricingInsightType.PRICE_REVIEW_DOWNWARD
    assert low_price_down.suggested_daily_price == Decimal("1.00")
    assert low_price_down.suggested_daily_price >= Decimal("0.00")
    assert str(low_price_down.suggested_daily_price) == "1.00"


def test_config_validation_rejects_invalid_thresholds_and_caps() -> None:
    with pytest.raises(ValueError):
        PricingInsightConfig(low_utilization_ratio=Decimal("1.00"), high_utilization_ratio=Decimal("1.00"))
    with pytest.raises(ValueError):
        PricingInsightConfig(upward_adjustment_pct=Decimal("20.00"), max_upward_adjustment_pct=Decimal("15.00"))
    with pytest.raises(ValueError):
        PricingInsightConfig(downward_adjustment_pct=Decimal("25.00"), max_downward_adjustment_pct=Decimal("20.00"))
    with pytest.raises(ValueError):
        PricingInsightConfig(upward_adjustment_pct=Decimal("0.00"))
    with pytest.raises(ValueError):
        PricingInsightConfig(horizon_periods=True)  # type: ignore[arg-type]


# --- DB-Backed Service & Read-Only Safety Tests ---


def test_service_deterministic_and_does_not_mutate_db_state(
    client: TestClient,
    db_session: Session,
    service: PricingInsightsService,
) -> None:
    _, user = _register_customer_headers(client, db_session)
    category = _create_category(db_session)
    product = _create_product(db_session, category=category, daily_rental_price=Decimal("400.00"))
    inventory = _create_warehouse_inventory(db_session, product=product, total_quantity=4, reserved_quantity=1)
    order, order_item = _seed_order_history(
        db_session,
        user=user,
        product=product,
        days_ago_and_qty=[(25, 2), (18, 2), (11, 2), (4, 2)],
    )
    reservation = InventoryReservation(
        inventory_id=inventory.id,
        order_item_id=order_item.id,
        quantity=1,
        rental_start_date=AS_OF_DATE + timedelta(days=5),
        rental_end_date=AS_OF_DATE + timedelta(days=6),
        status=ReservationStatus.ACTIVE,
    )
    payment = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.INITIATED,
        amount=order.estimated_total,
        currency="INR",
    )
    db_session.add_all([reservation, payment])
    db_session.commit()

    first = service.analyze_product(db_session, product.id, as_of_date=AS_OF_DATE)
    second = service.analyze_product(db_session, product.id, as_of_date=AS_OF_DATE)
    assert first == second
    assert first.insight == PricingInsightType.PRICE_MAINTAIN
    assert first.price_modified is False

    db_session.expire_all()
    persisted_prod = db_session.scalar(select(Product).where(Product.id == product.id))
    persisted_inv = db_session.scalar(select(Inventory).where(Inventory.id == inventory.id))
    persisted_res = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.id == reservation.id)
    )
    persisted_ord = db_session.scalar(select(Order).where(Order.id == order.id))
    persisted_pay = db_session.scalar(select(Payment).where(Payment.id == payment.id))
    assert persisted_prod is not None and persisted_prod.daily_rental_price == Decimal("400.00")
    assert persisted_inv is not None and persisted_inv.total_quantity == 4 and persisted_inv.reserved_quantity == 1
    assert persisted_res is not None and persisted_res.status == ReservationStatus.ACTIVE
    assert persisted_ord is not None and persisted_ord.estimated_total == order.estimated_total
    assert persisted_pay is not None and persisted_pay.status == PaymentStatus.INITIATED


def test_service_missing_inventory_and_missing_or_invalid_product_id(
    client: TestClient,
    db_session: Session,
    service: PricingInsightsService,
) -> None:
    _, user = _register_customer_headers(client, db_session, email="inv.check@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(db_session, category=category)
    _seed_order_history(
        db_session,
        user=user,
        product=product,
        days_ago_and_qty=[(12, 2), (8, 2), (4, 2)],
    )

    insight = service.analyze_product(
        db_session,
        product.id,
        as_of_date=AS_OF_DATE,
        lookback_periods=14,
    )
    assert insight.insight == PricingInsightType.INSUFFICIENT_DATA
    assert insight.current_available_stock is None
    assert insight.suggested_daily_price is None

    with pytest.raises(ForecastValidationError):
        service.analyze_product(db_session, "not-a-uuid", as_of_date=AS_OF_DATE)
    with pytest.raises(ForecastTargetNotFoundError):
        service.analyze_product(db_session, MISSING_UUID, as_of_date=AS_OF_DATE)


# --- Admin API & RBAC Tests ---


def test_admin_pricing_endpoints_enforce_authentication_and_super_admin_rbac(
    client: TestClient,
    db_session: Session,
) -> None:
    # Unauthenticated
    assert client.get(f"{ADMIN_PRICING_PREFIX}/products").status_code == 401
    assert client.get(f"{ADMIN_PRICING_PREFIX}/products/{PRODUCT_UUID}").status_code == 401

    # Customer token rejected
    customer_headers, _ = _register_customer_headers(client, db_session, email="cust.rbac@leasyt.example")
    assert client.get(f"{ADMIN_PRICING_PREFIX}/products", headers=customer_headers).status_code == 401

    # Non-super_admin admin roles forbidden
    ops_headers = _auth_headers_for_admin(
        client,
        db_session,
        email="ops.pricing@leasyt.example",
        role_names=["warehouse_ops"],
    )
    assert client.get(f"{ADMIN_PRICING_PREFIX}/products", headers=ops_headers).status_code == 403
    assert (
        client.get(f"{ADMIN_PRICING_PREFIX}/products/{PRODUCT_UUID}", headers=ops_headers).status_code
        == 403
    )


def test_admin_pricing_endpoints_return_expected_insights_and_validation_errors(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_headers = _auth_headers_for_admin(
        client,
        db_session,
        email="super.pricing@leasyt.example",
        role_names=["super_admin"],
    )
    _, user = _register_customer_headers(client, db_session, email="hist.api@leasyt.example")
    category = _create_category(db_session)

    upward_prod = _create_product(
        db_session,
        category=category,
        name="Alpha Drone",
        slug="alpha-drone",
        sku="GAD-DRN-1",
        daily_rental_price=Decimal("1000.00"),
    )
    downward_prod = _create_product(
        db_session,
        category=category,
        name="Beta Tripod",
        slug="beta-tripod",
        sku="GAD-TRP-1",
        daily_rental_price=Decimal("200.00"),
    )
    no_hist_prod = _create_product(
        db_session,
        category=category,
        name="Gamma Mic",
        slug="gamma-mic",
        sku="GAD-MIC-1",
        daily_rental_price=Decimal("150.00"),
    )

    _create_warehouse_inventory(db_session, product=upward_prod, total_quantity=2, code="BLR-1")
    _create_warehouse_inventory(db_session, product=downward_prod, total_quantity=25, code="BLR-2")
    _create_warehouse_inventory(db_session, product=no_hist_prod, total_quantity=5, code="BLR-3")

    _seed_order_history(
        db_session,
        user=user,
        product=upward_prod,
        days_ago_and_qty=[(12, 3), (8, 3), (4, 3)],
        prefix="ORD-UP",
    )
    _seed_order_history(
        db_session,
        user=user,
        product=downward_prod,
        days_ago_and_qty=[(12, 1), (8, 1), (4, 1)],
        prefix="ORD-DN",
    )

    list_res = client.get(
        f"{ADMIN_PRICING_PREFIX}/products",
        params={"as_of_date": AS_OF_DATE.isoformat(), "lookback_periods": 14, "horizon_periods": 7},
        headers=admin_headers,
    )
    assert list_res.status_code == 200
    payload = list_res.json()
    assert payload["total"] == 3
    assert [item["product_id"] for item in payload["items"]] == [
        upward_prod.id,
        downward_prod.id,
        no_hist_prod.id,
    ]
    assert [item["insight"] for item in payload["items"]] == [
        "PRICE_REVIEW_UPWARD",
        "PRICE_REVIEW_DOWNWARD",
        "INSUFFICIENT_DATA",
    ]
    assert payload["items"][0]["suggested_daily_price"] == "1100.00"
    assert payload["items"][1]["suggested_daily_price"] == "180.00"
    assert payload["items"][2]["suggested_daily_price"] is None

    single_res = client.get(
        f"{ADMIN_PRICING_PREFIX}/products/{upward_prod.id}",
        params={
            "as_of_date": AS_OF_DATE.isoformat(),
            "lookback_periods": 14,
            "horizon_periods": 7,
            "upward_adjustment_pct": "12.50",
        },
        headers=admin_headers,
    )
    assert single_res.status_code == 200
    single_data = single_res.json()
    assert single_data["insight"] == "PRICE_REVIEW_UPWARD"
    assert single_data["current_daily_price"] == "1000.00"
    assert single_data["suggested_daily_price"] == "1125.00"
    assert single_data["suggested_change_pct"] == "12.50"
    assert single_data["is_advisory_only"] is True
    assert single_data["price_modified"] is False

    # Future dates must return HTTP 422.
    assert (
        client.get(
            f"{ADMIN_PRICING_PREFIX}/products",
            params={"as_of_date": (date.today() + timedelta(days=1)).isoformat()},
            headers=admin_headers,
        ).status_code
        == 422
    )
    # Invalid UUID, missing product, and invalid threshold ratios
    assert (
        client.get(f"{ADMIN_PRICING_PREFIX}/products/not-a-uuid", headers=admin_headers).status_code
        == 422
    )
    assert (
        client.get(f"{ADMIN_PRICING_PREFIX}/products/{MISSING_UUID}", headers=admin_headers).status_code
        == 404
    )
    assert (
        client.get(
            f"{ADMIN_PRICING_PREFIX}/products/{upward_prod.id}",
            params={"low_utilization_ratio": "1.50", "high_utilization_ratio": "1.00"},
            headers=admin_headers,
        ).status_code
        == 422
    )