from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, timedelta
from decimal import Decimal
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models import (
    Category,
    Inventory,
    Order,
    OrderItem,
    OrderStatus,
    PaymentMethod,
    Product,
    User,
    Warehouse,
)
from app.schemas.forecasting import (
    ForecastConfig,
    ForecastDataSource,
    ForecastInterval,
    ForecastMethod,
    ForecastStatus,
    HistoricalDemandPoint,
    InventoryPlanningSignal,
)
from app.services.ml.demand_aggregation import (
    DemandObservation,
    ForecastTargetNotFoundError,
    ForecastValidationError,
    build_continuous_demand_series,
)
from app.services.ml.demand_forecasting import (
    DemandForecastingEngine,
    DemandForecastingService,
)

DEFAULT_PAYMENT_METHOD = next(iter(PaymentMethod))
AS_OF_DATE = date(2026, 5, 31)
MISSING_UUID = "00000000-0000-4000-8000-000000000999"


@pytest.fixture()
def test_engine() -> Generator[Engine, None, None]:
    """Create an isolated in-memory SQLite engine with foreign keys enabled."""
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
def service() -> DemandForecastingService:
    return DemandForecastingService()


@pytest.fixture()
def engine() -> DemandForecastingEngine:
    return DemandForecastingEngine()


def _create_customer(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    *,
    email: str = "forecast.customer@leasyt.example",
    full_name: str = "Meera Krishnan",
) -> User:
    def _override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": full_name,
                    "email": email,
                    "password": "StrongPassword123!",
                },
            )
            assert resp.status_code in (200, 201), resp.text
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous

    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


def _create_category(
    db_session: Session,
    *,
    name: str = "Gadgets",
    slug: str = "gadgets",
    is_active: bool = True,
) -> Category:
    category = Category(name=name, slug=slug, is_active=is_active)
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def _create_product(
    db_session: Session,
    *,
    category: Category,
    name: str = "Sony Mirrorless Camera",
    slug: str = "sony-mirrorless-camera",
    sku: str = "GAD-CAM-01",
    daily_rental_price: Decimal = Decimal("500.00"),
    is_active: bool = True,
) -> Product:
    product = Product(
        category_id=category.id,
        name=name,
        slug=slug,
        sku=sku,
        daily_rental_price=daily_rental_price,
        security_deposit=Decimal("2000.00"),
        is_active=is_active,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _create_warehouse_and_inventory(
    db_session: Session,
    *,
    product: Product,
    total_quantity: int,
    reserved_quantity: int = 0,
    code: str = "BLR-HUB-01",
    is_active: bool = True,
) -> Warehouse:
    warehouse = Warehouse(
        name=f"Warehouse {code}",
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
    db_session.add(
        Inventory(
            product_id=product.id,
            warehouse_id=warehouse.id,
            total_quantity=total_quantity,
            reserved_quantity=reserved_quantity,
        )
    )
    db_session.commit()
    return warehouse


def _create_order_with_items(
    db_session: Session,
    *,
    user: User,
    order_reference: str,
    status: OrderStatus,
    items: list[tuple[Product, date, int, int]],
) -> Order:
    order = Order(
        order_reference=order_reference,
        user_id=user.id,
        status=status,
        payment_method=DEFAULT_PAYMENT_METHOD,
    )
    db_session.add(order)
    db_session.flush()

    for product, start_date, quantity, duration_days in items:
        db_session.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name_snapshot=product.name,
                product_sku_snapshot=product.sku,
                category_name_snapshot=product.category.name,
                daily_rental_price_snapshot=product.daily_rental_price,
                security_deposit_snapshot=product.security_deposit,
                rental_start_date=start_date,
                rental_duration_days=duration_days,
                rental_end_date=start_date + timedelta(days=duration_days - 1),
                quantity=quantity,
            )
        )
    db_session.commit()
    db_session.refresh(order)
    return order


# --- Pure Engine & Aggregation Unit Tests ---


def test_continuous_series_fills_missing_dates_and_deduplicates() -> None:
    start = date(2026, 5, 1)
    end = date(2026, 5, 5)
    observations = [
        DemandObservation("item-1", "ord-1", date(2026, 5, 1), 2),
        DemandObservation("item-1", "ord-1", date(2026, 5, 1), 2),  # duplicate item ignored
        DemandObservation("item-2", "ord-1", date(2026, 5, 1), 1),  # same order
        DemandObservation("item-3", "ord-2", date(2026, 5, 4), 3),
        DemandObservation("item-4", "ord-3", date(2026, 5, 6), 5),  # outside/future ignored
    ]

    series = build_continuous_demand_series(
        observations,
        history_start=start,
        history_end=end,
        interval=ForecastInterval.DAILY,
    )

    assert [(p.period_start, p.units_demanded, p.order_count) for p in series] == [
        (date(2026, 5, 1), 3, 1),
        (date(2026, 5, 2), 0, 0),
        (date(2026, 5, 3), 0, 0),
        (date(2026, 5, 4), 3, 1),
        (date(2026, 5, 5), 0, 0),
    ]


def test_engine_rejects_future_data_leakage_and_invalid_inputs(
    engine: DemandForecastingEngine,
) -> None:
    config = ForecastConfig()
    future_series = [
        HistoricalDemandPoint(
            period_start=AS_OF_DATE + timedelta(days=1),
            period_end=AS_OF_DATE + timedelta(days=1),
            units_demanded=4,
            order_count=2,
        )
    ]

    with pytest.raises(ForecastValidationError):
        engine.forecast_series(future_series, as_of_date=AS_OF_DATE, config=config)

    with pytest.raises(ForecastValidationError):
        engine.forecast_series([], as_of_date=datetime(2026, 5, 31, 12, 0), config=config)  # type: ignore[arg-type]

    with pytest.raises(ForecastValidationError):
        DemandObservation("item-1", "ord-1", AS_OF_DATE, 0)
    with pytest.raises(ForecastValidationError):
        DemandObservation("item-1", "ord-1", AS_OF_DATE, -2)
    with pytest.raises(ForecastValidationError):
        DemandObservation("item-1", "ord-1", AS_OF_DATE, True)  # type: ignore[arg-type]


def test_config_rejects_invalid_horizons_and_booleans() -> None:
    for bad_horizon in (0, -3, True, 91, 2.5):
        with pytest.raises(ValueError):
            ForecastConfig(horizon_periods=bad_horizon)  # type: ignore[arg-type]

    for bad_lookback in (0, -1, True, 366):
        with pytest.raises(ValueError):
            ForecastConfig(lookback_periods=bad_lookback)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        HistoricalDemandPoint(
            period_start=AS_OF_DATE,
            period_end=AS_OF_DATE,
            units_demanded=-1,
            order_count=0,
        )


def test_engine_trailing_moving_average_and_non_negativity(
    engine: DemandForecastingEngine,
) -> None:
    # 14 daily periods -> uses trailing moving average (window=7)
    start = AS_OF_DATE - timedelta(days=13)
    series = [
        HistoricalDemandPoint(
            period_start=start + timedelta(days=i),
            period_end=start + timedelta(days=i),
            units_demanded=2 if i in (7, 10, 13) else 0,
            order_count=1 if i in (7, 10, 13) else 0,
        )
        for i in range(14)
    ]
    config = ForecastConfig(
        interval=ForecastInterval.DAILY,
        horizon_periods=5,
        lookback_periods=14,
        moving_average_window=7,
    )

    result = engine.forecast_series(series, as_of_date=AS_OF_DATE, config=config)

    assert result.status == ForecastStatus.OK
    assert result.method == ForecastMethod.TRAILING_MOVING_AVERAGE
    assert result.is_sufficient_data is True
    assert result.total_units_demanded == 6
    assert result.non_zero_periods == 3
    assert len(result.forecast_periods) == 5
    expected_daily = round(6 / 7, 4)
    assert all(p.predicted_demand == pytest.approx(expected_daily) for p in result.forecast_periods)
    assert all(p.predicted_demand >= 0.0 for p in result.forecast_periods)
    assert result.forecast_periods[0].period_start == AS_OF_DATE + timedelta(days=1)


def test_engine_weekly_seasonal_naive_captures_weekend_demand(
    engine: DemandForecastingEngine,
) -> None:
    # 28 daily periods ending on Sunday 2026-05-31; demand occurs only on Saturdays (2 units each).
    start = AS_OF_DATE - timedelta(days=27)
    series = []
    for i in range(28):
        day = start + timedelta(days=i)
        qty = 2 if day.weekday() == 5 else 0
        series.append(
            HistoricalDemandPoint(
                period_start=day,
                period_end=day,
                units_demanded=qty,
                order_count=1 if qty > 0 else 0,
            )
        )

    config = ForecastConfig(
        interval=ForecastInterval.DAILY,
        horizon_periods=7,
        lookback_periods=28,
    )
    result = engine.forecast_series(series, as_of_date=AS_OF_DATE, config=config)

    assert result.status == ForecastStatus.OK
    assert result.method == ForecastMethod.SEASONAL_NAIVE_WEEKLY
    assert result.total_predicted_demand == pytest.approx(2.0)
    saturday_preds = [p.predicted_demand for p in result.forecast_periods if p.period_start.weekday() == 5]
    weekday_preds = [p.predicted_demand for p in result.forecast_periods if p.period_start.weekday() != 5]
    assert saturday_preds == [pytest.approx(2.0)]
    assert all(pred == pytest.approx(0.0) for pred in weekday_preds)


# --- Database-Backed Service Integration Tests ---


def test_product_forecast_filters_order_statuses_and_prevents_leakage(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    service: DemandForecastingService,
) -> None:
    user = _create_customer(db_session_factory, db_session)
    category = _create_category(db_session, name="Gadgets", slug="gadgets")
    product = _create_product(db_session, category=category)
    _create_warehouse_and_inventory(db_session, product=product, total_quantity=10, reserved_quantity=2)

    # Qualifying historical orders across non-cancelled, non-pending lifecycle statuses
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-HIST-001",
        status=OrderStatus.CONFIRMED,
        items=[(product, AS_OF_DATE - timedelta(days=12), 2, 2)],
    )
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-HIST-002",
        status=OrderStatus.DELIVERED,
        items=[
            (product, AS_OF_DATE - timedelta(days=6), 1, 2),
            (product, AS_OF_DATE - timedelta(days=5), 2, 2),
        ],
    )
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-HIST-003",
        status=OrderStatus.COMPLETED,
        items=[(product, AS_OF_DATE - timedelta(days=2), 1, 1)],
    )
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-HIST-004",
        status=OrderStatus.RETURN_REQUESTED,
        items=[(product, AS_OF_DATE - timedelta(days=1), 1, 1)],
    )

    # Excluded statuses: PENDING, CANCELLATION_REQUESTED, CANCELLED
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-EXCL-PEND",
        status=OrderStatus.PENDING,
        items=[(product, AS_OF_DATE - timedelta(days=3), 5, 2)],
    )
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-EXCL-CREQ",
        status=OrderStatus.CANCELLATION_REQUESTED,
        items=[(product, AS_OF_DATE - timedelta(days=4), 4, 2)],
    )
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-EXCL-CANC",
        status=OrderStatus.CANCELLED,
        items=[(product, AS_OF_DATE - timedelta(days=5), 6, 2)],
    )

    # Future rental after as_of_date must NOT leak into history or predictions
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-FUT-001",
        status=OrderStatus.CONFIRMED,
        items=[(product, AS_OF_DATE + timedelta(days=2), 9, 2)],
    )

    forecast = service.forecast_product_demand(
        db_session,
        product.id,
        as_of_date=AS_OF_DATE,
        interval=ForecastInterval.DAILY,
        horizon_periods=7,
        lookback_periods=28,
    )

    assert forecast.status == ForecastStatus.OK
    assert forecast.method == ForecastMethod.SEASONAL_NAIVE_WEEKLY
    assert forecast.data_source == ForecastDataSource.DATABASE_HISTORY
    assert forecast.is_simulated is False
    assert forecast.total_units_demanded == 7
    assert forecast.total_orders == 4
    assert forecast.non_zero_periods == 5
    assert forecast.current_available_stock == 8
    assert forecast.total_predicted_demand is not None
    assert forecast.total_predicted_demand >= 0.0
    assert forecast.planning_signal == InventoryPlanningSignal.SUFFICIENT_CURRENT_STOCK
    assert len(forecast.historical_series) == 28
    assert len(forecast.forecast_periods) == 7

    # No customer PII appears in serialized forecast output
    serialized = json.dumps(forecast.model_dump(mode="json"))
    for pii in ("forecast.customer@leasyt.example", "Meera Krishnan", user.id, "ORD-HIST"):
        assert pii not in serialized


def test_category_forecast_aggregates_products_and_deleted_product_snapshots(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    service: DemandForecastingService,
) -> None:
    user = _create_customer(db_session_factory, db_session, email="cat.cust@leasyt.example")
    costumes = _create_category(db_session, name="Costumes", slug="costumes")
    books = _create_category(db_session, name="Books", slug="books")

    sherwani = _create_product(
        db_session, category=costumes, name="Royal Sherwani", slug="royal-sherwani", sku="COS-1"
    )
    lehenga = _create_product(
        db_session, category=costumes, name="Silk Lehenga", slug="silk-lehenga", sku="COS-2"
    )
    deleted_costume = _create_product(
        db_session, category=costumes, name="Vintage Cape", slug="vintage-cape", sku="COS-3"
    )
    novel = _create_product(
        db_session, category=books, name="Clean Code", slug="clean-code", sku="BK-1"
    )

    # Order 1 has two items in Costumes on same day -> order_count must be 1 for that day
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-CAT-01",
        status=OrderStatus.DELIVERED,
        items=[
            (sherwani, AS_OF_DATE - timedelta(days=10), 2, 2),
            (lehenga, AS_OF_DATE - timedelta(days=10), 1, 2),
            (novel, AS_OF_DATE - timedelta(days=10), 4, 2),
        ],
    )
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-CAT-02",
        status=OrderStatus.COMPLETED,
        items=[(sherwani, AS_OF_DATE - timedelta(days=5), 2, 2)],
    )
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-CAT-03",
        status=OrderStatus.CONFIRMED,
        items=[(deleted_costume, AS_OF_DATE - timedelta(days=1), 3, 2)],
    )

    # Delete product -> OrderItem.product_id becomes NULL, category_name_snapshot retains Costumes
    db_session.delete(deleted_costume)
    db_session.commit()

    cat_forecast = service.forecast_category_demand(
        db_session,
        costumes.id,
        as_of_date=AS_OF_DATE,
        interval=ForecastInterval.DAILY,
        horizon_periods=7,
        lookback_periods=14,
    )

    assert cat_forecast.status == ForecastStatus.OK
    assert cat_forecast.method == ForecastMethod.TRAILING_MOVING_AVERAGE
    assert cat_forecast.total_units_demanded == 8
    assert cat_forecast.total_orders == 3
    assert cat_forecast.non_zero_periods == 3
    assert cat_forecast.total_predicted_demand == pytest.approx(5.0, abs=0.001)


def test_weekly_interval_forecasting(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    service: DemandForecastingService,
) -> None:
    user = _create_customer(db_session_factory, db_session, email="week.cust@leasyt.example")
    jewellery = _create_category(db_session, name="Jewellery", slug="jewellery")
    choker = _create_product(
        db_session, category=jewellery, name="Kundan Choker", slug="kundan-choker", sku="JWL-1"
    )

    for idx, days_ago in enumerate((25, 18, 11, 2), start=1):
        _create_order_with_items(
            db_session,
            user=user,
            order_reference=f"ORD-WK-{idx}",
            status=OrderStatus.COMPLETED,
            items=[(choker, AS_OF_DATE - timedelta(days=days_ago), 2, 2)],
        )

    forecast = service.forecast_product_demand(
        db_session,
        choker.id,
        as_of_date=AS_OF_DATE,
        interval=ForecastInterval.WEEKLY,
        horizon_periods=4,
        lookback_periods=4,
    )

    assert forecast.status == ForecastStatus.OK
    assert forecast.method == ForecastMethod.TRAILING_MOVING_AVERAGE
    assert forecast.history_periods == 4
    assert forecast.non_zero_periods == 4
    assert forecast.total_units_demanded == 8
    assert forecast.total_predicted_demand == pytest.approx(8.0)
    assert len(forecast.forecast_periods) == 4
    assert forecast.forecast_periods[0].period_start == AS_OF_DATE + timedelta(days=1)
    assert forecast.forecast_periods[0].period_end == AS_OF_DATE + timedelta(days=7)


def test_insufficient_historical_data_and_empty_dataset(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    service: DemandForecastingService,
) -> None:
    assert service.forecast_all_products(db_session, as_of_date=AS_OF_DATE) == []
    assert service.forecast_all_categories(db_session, as_of_date=AS_OF_DATE) == []

    user = _create_customer(db_session_factory, db_session, email="sparse.cust@leasyt.example")
    accessories = _create_category(db_session, name="Accessories", slug="accessories")
    clutch = _create_product(
        db_session, category=accessories, name="Designer Clutch", slug="designer-clutch", sku="ACC-1"
    )
    _create_warehouse_and_inventory(db_session, product=clutch, total_quantity=3)

    # Zero historical orders
    empty_forecast = service.forecast_product_demand(
        db_session, clutch.id, as_of_date=AS_OF_DATE
    )
    assert empty_forecast.status == ForecastStatus.INSUFFICIENT_DATA
    assert empty_forecast.method == ForecastMethod.INSUFFICIENT_DATA
    assert empty_forecast.is_sufficient_data is False
    assert empty_forecast.total_predicted_demand is None
    assert empty_forecast.forecast_periods == []
    assert empty_forecast.planning_signal == InventoryPlanningSignal.INSUFFICIENT_DATA

    # Sparse demand (only 1 non-zero day < default 3)
    _create_order_with_items(
        db_session,
        user=user,
        order_reference="ORD-SPARSE-01",
        status=OrderStatus.COMPLETED,
        items=[(clutch, AS_OF_DATE - timedelta(days=2), 2, 1)],
    )
    sparse_forecast = service.forecast_product_demand(
        db_session, clutch.id, as_of_date=AS_OF_DATE
    )
    assert sparse_forecast.status == ForecastStatus.INSUFFICIENT_DATA
    assert sparse_forecast.total_units_demanded == 2
    assert sparse_forecast.total_orders == 1
    assert sparse_forecast.total_predicted_demand is None
    assert sparse_forecast.forecast_periods == []


def test_planning_signal_and_deterministic_batch_forecasts(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    service: DemandForecastingService,
) -> None:
    user = _create_customer(db_session_factory, db_session, email="plan.cust@leasyt.example")
    gadgets = _create_category(db_session, name="Gadgets", slug="gadgets")
    high_demand = _create_product(
        db_session, category=gadgets, name="High Demand Drone", slug="high-demand-drone", sku="GAD-DRN-1"
    )
    low_demand = _create_product(
        db_session, category=gadgets, name="Low Demand Tripod", slug="low-demand-tripod", sku="GAD-TRP-1"
    )

    _create_warehouse_and_inventory(db_session, product=high_demand, total_quantity=2, code="BLR-A")
    _create_warehouse_and_inventory(db_session, product=low_demand, total_quantity=20, code="BLR-B")

    for idx, days_ago in enumerate((12, 8, 4), start=1):
        _create_order_with_items(
            db_session,
            user=user,
            order_reference=f"ORD-PLAN-H-{idx}",
            status=OrderStatus.DELIVERED,
            items=[(high_demand, AS_OF_DATE - timedelta(days=days_ago), 3, 2)],
        )
        _create_order_with_items(
            db_session,
            user=user,
            order_reference=f"ORD-PLAN-L-{idx}",
            status=OrderStatus.DELIVERED,
            items=[(low_demand, AS_OF_DATE - timedelta(days=days_ago), 1, 2)],
        )

    first_run = service.forecast_all_products(
        db_session,
        as_of_date=AS_OF_DATE,
        interval=ForecastInterval.DAILY,
        horizon_periods=7,
        lookback_periods=14,
    )
    second_run = service.forecast_all_products(
        db_session,
        as_of_date=AS_OF_DATE,
        interval=ForecastInterval.DAILY,
        horizon_periods=7,
        lookback_periods=14,
    )

    assert first_run == second_run
    assert [item.product_id for item in first_run] == [high_demand.id, low_demand.id]
    assert first_run[0].planning_signal == InventoryPlanningSignal.PLAN_ADDITIONAL_STOCK
    assert first_run[1].planning_signal == InventoryPlanningSignal.SUFFICIENT_CURRENT_STOCK

    # Forecasting never mutates inventory
    db_session.expire_all()
    high_inv = db_session.scalar(select(Inventory).where(Inventory.product_id == high_demand.id))
    assert high_inv is not None
    assert high_inv.total_quantity == 2
    assert high_inv.reserved_quantity == 0


def test_invalid_ids_and_missing_targets_raise_expected_errors(
    db_session: Session,
    service: DemandForecastingService,
) -> None:
    for bad_id in ("", "not-a-uuid", "00000000-0000-4000-8000-00000000000A", 123):
        with pytest.raises(ForecastValidationError):
            service.forecast_product_demand(db_session, bad_id, as_of_date=AS_OF_DATE)  # type: ignore[arg-type]
        with pytest.raises(ForecastValidationError):
            service.forecast_category_demand(db_session, bad_id, as_of_date=AS_OF_DATE)  # type: ignore[arg-type]

    with pytest.raises(ForecastTargetNotFoundError):
        service.forecast_product_demand(db_session, MISSING_UUID, as_of_date=AS_OF_DATE)
    with pytest.raises(ForecastTargetNotFoundError):
        service.forecast_category_demand(db_session, MISSING_UUID, as_of_date=AS_OF_DATE)