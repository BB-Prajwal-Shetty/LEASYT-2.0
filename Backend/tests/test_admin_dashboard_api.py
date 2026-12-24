from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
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
    Order,
    OrderAddress,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Product,
    Refund,
    RefundStatus,
    User,
    UserAddress,
    Warehouse,
)
from app.models.admin import AdminRole, AdminUser
from app.services.auth_service import create_user_access_token
from app.services.admin_auth_service import create_admin_access_token

DASHBOARD_ENDPOINT = "/api/v1/admin/dashboard"
TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-admin-dashboard-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
ADMIN_PASSWORD = "AdminStrongPassword123!"
CUSTOMER_PASSWORD = "CustomerStrongPassword123!"
DEFAULT_PAYMENT_METHOD = next(iter(PaymentMethod))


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
def db_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(
    db_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


def _create_role(db_session: Session, name: str) -> AdminRole:
    role = db_session.scalar(select(AdminRole).where(AdminRole.name == name))
    if role is not None:
        return role
    role = AdminRole(name=name)
    db_session.add(role)
    db_session.commit()
    db_session.refresh(role)
    return role


def _admin_headers(
    db_session: Session,
    *,
    email: str,
    role_names: list[str],
    is_active: bool = True,
) -> dict[str, str]:
    """Issue a signed admin_access Bearer token without triggering login rate limits."""
    roles = [_create_role(db_session, name) for name in role_names]
    admin = AdminUser(
        full_name="Priya Nair",
        email=email,
        password_hash=security.hash_password(ADMIN_PASSWORD),
        is_active=is_active,
        roles=roles,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)

    token = create_admin_access_token(admin)
    return {"Authorization": f"Bearer {token}"}


def _create_customer(
    db_session: Session,
    *,
    full_name: str = "Aarav Sharma",
    email: str = "aarav.sharma@leasyt.example",
    phone: str = "9876543210",
) -> User:
    user = User(
        full_name=full_name,
        email=email,
        phone=phone,
        password_hash=security.hash_password(CUSTOMER_PASSWORD),
        is_active=True,
        email_verified=False,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _create_category(
    db_session: Session,
    *,
    name: str = "Cameras",
    slug: str = "cameras",
) -> Category:
    category = Category(name=name, slug=slug, is_active=True)
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


def _create_product(
    db_session: Session,
    *,
    category_id: str,
    name: str,
    slug: str,
    sku: str,
    is_active: bool = True,
) -> Product:
    product = Product(
        category_id=category_id,
        name=name,
        slug=slug,
        sku=sku,
        daily_rental_price=Decimal("300.00"),
        security_deposit=Decimal("1000.00"),
        is_active=is_active,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _create_warehouse(
    db_session: Session,
    *,
    name: str,
    code: str,
) -> Warehouse:
    warehouse = Warehouse(
        name=name,
        code=code,
        address="100 Feet Road",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        is_active=True,
    )
    db_session.add(warehouse)
    db_session.commit()
    db_session.refresh(warehouse)
    return warehouse


def _create_order(
    db_session: Session,
    *,
    user_id: str,
    order_reference: str,
    status_value: OrderStatus,
    created_at: datetime,
    estimated_total: Decimal = Decimal("9999.00"),
    items: list[tuple[str | None, str, str, int]] | None = None,
) -> Order:
    order = Order(
        order_reference=order_reference,
        user_id=user_id,
        status=status_value,
        payment_method=DEFAULT_PAYMENT_METHOD,
        rental_subtotal=estimated_total,
        discount_amount=Decimal("0.00"),
        delivery_fee=Decimal("0.00"),
        security_deposit=Decimal("0.00"),
        estimated_total=estimated_total,
        created_at=created_at,
        updated_at=created_at,
    )
    db_session.add(order)
    db_session.flush()

    start_d = created_at.date()
    for product_id, product_name, product_sku, qty in items or []:
        db_session.add(
            OrderItem(
                order_id=order.id,
                product_id=product_id,
                product_name_snapshot=product_name,
                product_sku_snapshot=product_sku,
                category_name_snapshot="Cameras",
                daily_rental_price_snapshot=Decimal("300.00"),
                security_deposit_snapshot=Decimal("1000.00"),
                rental_start_date=start_d,
                rental_duration_days=2,
                rental_end_date=start_d + timedelta(days=1),
                quantity=qty,
            )
        )

    db_session.add(
        OrderAddress(
            order_id=order.id,
            recipient_name="Secret Recipient Name",
            phone="9998887776",
            address_line_1="Secret Street 42",
            locality="Koramangala",
            postal_code="560034",
            city="Bengaluru",
            state="Karnataka",
        )
    )
    db_session.commit()
    db_session.refresh(order)
    return order


# --- Authentication & RBAC Tests ---


def test_dashboard_requires_authentication(client: TestClient) -> None:
    assert client.get(DASHBOARD_ENDPOINT).status_code == 401
    assert (
        client.get(
            DASHBOARD_ENDPOINT,
            headers={"Authorization": "Bearer invalid-token"},
        ).status_code
        == 401
    )


def test_dashboard_rejects_customer_token(
    client: TestClient,
    db_session: Session,
) -> None:
    customer = _create_customer(db_session)
    customer_token = create_user_access_token(customer)
    customer_headers = {
        "Authorization": f"Bearer {customer_token}"
    }

    response = client.get(
        DASHBOARD_ENDPOINT,
        headers=customer_headers,
    )

    assert response.status_code == 401


def test_dashboard_rejects_warehouse_ops_and_unrelated_admin_roles(
    client: TestClient,
    db_session: Session,
) -> None:
    ops_headers = _admin_headers(
        db_session,
        email="ops.dash@leasyt.example",
        role_names=["warehouse_ops"],
    )
    support_headers = _admin_headers(
        db_session,
        email="support.dash@leasyt.example",
        role_names=["support"],
    )
    inactive_super_headers = _admin_headers(
        db_session,
        email="inactive.super.dash@leasyt.example",
        role_names=["super_admin"],
        is_active=False,
    )

    assert client.get(DASHBOARD_ENDPOINT, headers=ops_headers).status_code == 403
    assert client.get(DASHBOARD_ENDPOINT, headers=support_headers).status_code == 403
    assert (
        client.get(DASHBOARD_ENDPOINT, headers=inactive_super_headers).status_code == 403
    )


def test_super_admin_can_access_dashboard(
    client: TestClient,
    db_session: Session,
) -> None:
    super_headers = _admin_headers(
        db_session,
        email="super.dash@leasyt.example",
        role_names=["super_admin"],
    )

    assert client.get(DASHBOARD_ENDPOINT, headers=super_headers).status_code == 200


# --- Empty Database & Schema Structure Tests ---


def test_empty_database_returns_zero_metrics_and_all_statuses(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _admin_headers(
        db_session,
        email="empty.dash@leasyt.example",
        role_names=["super_admin"],
    )

    today = datetime.now(timezone.utc).date()
    expected_start = today - timedelta(days=6)

    res = client.get(DASHBOARD_ENDPOINT, headers=headers)
    assert res.status_code == 200
    data = res.json()

    assert data["start_date"] == expected_start.isoformat()
    assert data["end_date"] == today.isoformat()
    assert data["overview"] == {
        "total_customers": 0,
        "total_products": 0,
        "active_products": 0,
        "inactive_products": 0,
        "total_orders": 0,
    }
    assert data["order_analytics"]["counts_by_status"] == {
        status.value: 0 for status in OrderStatus
    }
    assert data["revenue_analytics"] == {
        "currency": "INR",
        "gross_successful_payments": "0.00",
        "completed_refunds": "0.00",
        "net_revenue": "0.00",
    }
    assert data["top_rented_products"] == []
    assert data["inventory_analytics"] == {
        "total_quantity": 0,
        "reserved_quantity": 0,
        "available_quantity": 0,
    }
    assert len(data["daily_trends"]) == 7
    assert [d["date"] for d in data["daily_trends"]] == [
        (expected_start + timedelta(days=i)).isoformat() for i in range(7)
    ]
    assert all(
        d["order_count"] == 0 and d["successful_payment_total"] == "0.00"
        for d in data["daily_trends"]
    )


# --- Date Filtering & Validation Tests ---


def test_invalid_and_oversized_date_ranges_return_422(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _admin_headers(
        db_session,
        email="dates.invalid@leasyt.example",
        role_names=["super_admin"],
    )

    # start_date later than end_date -> 422
    assert (
        client.get(
            DASHBOARD_ENDPOINT,
            params={"start_date": "2026-12-10", "end_date": "2026-12-05"},
            headers=headers,
        ).status_code
        == 422
    )
    # Malformed date -> 422
    assert (
        client.get(
            DASHBOARD_ENDPOINT,
            params={"start_date": "not-a-date"},
            headers=headers,
        ).status_code
        == 422
    )
    # 367 inclusive days -> 422
    assert (
        client.get(
            DASHBOARD_ENDPOINT,
            params={"start_date": "2024-01-01", "end_date": "2025-01-01"},
            headers=headers,
        ).status_code
        == 422
    )
    # Exactly 366 inclusive days (leap year) -> 200
    max_ok = client.get(
        DASHBOARD_ENDPOINT,
        params={"start_date": "2024-01-01", "end_date": "2024-12-31"},
        headers=headers,
    )
    assert max_ok.status_code == 200
    assert len(max_ok.json()["daily_trends"]) == 366


def test_date_filtering_single_and_inclusive_utc_boundaries(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _admin_headers(
        db_session,
        email="dates.filter@leasyt.example",
        role_names=["super_admin"],
    )
    user = _create_customer(db_session, email="dates.cust@leasyt.example")

    _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-BEFORE",
        status_value=OrderStatus.PENDING,
        created_at=datetime(2026, 12, 9, 23, 59, 59, tzinfo=timezone.utc),
    )
    _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-START",
        status_value=OrderStatus.CONFIRMED,
        created_at=datetime(2026, 12, 10, 0, 0, 0, tzinfo=timezone.utc),
    )
    _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-END",
        status_value=OrderStatus.DELIVERED,
        created_at=datetime(2026, 12, 11, 23, 59, 59, tzinfo=timezone.utc),
    )
    _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-AFTER",
        status_value=OrderStatus.COMPLETED,
        created_at=datetime(2026, 12, 12, 0, 0, 0, tzinfo=timezone.utc),
    )

    range_res = client.get(
        DASHBOARD_ENDPOINT,
        params={"start_date": "2026-12-10", "end_date": "2026-12-11"},
        headers=headers,
    )
    assert range_res.status_code == 200
    range_data = range_res.json()
    assert range_data["overview"]["total_customers"] == 1
    assert range_data["overview"]["total_orders"] == 2
    assert range_data["order_analytics"]["counts_by_status"]["confirmed"] == 1
    assert range_data["order_analytics"]["counts_by_status"]["delivered"] == 1
    assert range_data["order_analytics"]["counts_by_status"]["pending"] == 0
    assert range_data["order_analytics"]["counts_by_status"]["completed"] == 0

    single_res = client.get(
        DASHBOARD_ENDPOINT,
        params={"start_date": "2026-12-10"},
        headers=headers,
    )
    assert single_res.status_code == 200
    single_data = single_res.json()
    assert single_data["start_date"] == "2026-12-10"
    assert single_data["end_date"] == "2026-12-10"
    assert single_data["overview"]["total_orders"] == 1

    end_only_res = client.get(
        DASHBOARD_ENDPOINT,
        params={"end_date": "2026-12-11"},
        headers=headers,
    )
    assert end_only_res.status_code == 200
    end_only_data = end_only_res.json()
    assert end_only_data["start_date"] == "2026-12-11"
    assert end_only_data["end_date"] == "2026-12-11"
    assert end_only_data["overview"]["total_orders"] == 1


# --- Revenue, Currency & Payment updated_at Tests ---


def test_revenue_uses_payment_updated_at_inr_only_and_completed_refunds(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _admin_headers(
        db_session,
        email="rev.super@leasyt.example",
        role_names=["super_admin"],
    )
    user = _create_customer(db_session, email="rev.cust@leasyt.example")

    in_day_1 = datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc)
    in_day_2 = datetime(2026, 12, 6, 15, 30, 0, tzinfo=timezone.utc)
    out_of_range = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)

    # Large estimated_total must NOT affect revenue calculations
    order = _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-REV-1",
        status_value=OrderStatus.COMPLETED,
        created_at=in_day_1,
        estimated_total=Decimal("99999.00"),
    )

    # Payment created before range but updated to SUCCEEDED inside range -> MUST count on updated_at
    p_succ_1 = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("1250.50"),
        currency="INR",
        provider="razorpay",
        transaction_reference="pay_secret_succ_1",
        created_at=out_of_range,
        updated_at=in_day_1,
    )
    p_succ_2 = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("749.50"),
        currency="INR",
        provider="razorpay",
        transaction_reference="pay_secret_succ_2",
        created_at=in_day_2,
        updated_at=in_day_2,
    )
    # Created inside range, updated outside range -> MUST be excluded
    p_updated_out = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("900.00"),
        currency="INR",
        created_at=in_day_1,
        updated_at=out_of_range,
    )
    # Non-INR succeeded payment -> MUST be excluded from INR totals
    p_usd = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("5000.00"),
        currency="USD",
        created_at=in_day_1,
        updated_at=in_day_1,
    )
    # Excluded payment statuses
    p_excluded = [
        Payment(
            order_id=order.id,
            payment_method=DEFAULT_PAYMENT_METHOD,
            status=status_val,
            amount=Decimal("500.00"),
            currency="INR",
            created_at=in_day_1,
            updated_at=in_day_1,
        )
        for status_val in (
            PaymentStatus.INITIATED,
            PaymentStatus.PENDING,
            PaymentStatus.FAILED,
            PaymentStatus.CANCELLED,
        )
    ]
    db_session.add_all([p_succ_1, p_succ_2, p_updated_out, p_usd, *p_excluded])
    db_session.flush()

    # Completed INR refund updated inside range -> MUST count
    r_completed_in = Refund(
        order_id=order.id,
        payment_id=p_succ_1.id,
        amount=Decimal("300.25"),
        status=RefundStatus.COMPLETED,
        reason="Partial deposit adjustment.",
        external_reference="rfnd_secret_comp_1",
        created_at=out_of_range,
        updated_at=in_day_2,
    )
    # Completed refund linked to non-INR payment -> MUST be excluded
    r_usd = Refund(
        order_id=order.id,
        payment_id=p_usd.id,
        amount=Decimal("1000.00"),
        status=RefundStatus.COMPLETED,
        reason="USD refund.",
        created_at=in_day_1,
        updated_at=in_day_1,
    )
    # Excluded refund statuses and out-of-range completed refund
    r_excluded = [
        Refund(
            order_id=order.id,
            payment_id=p_succ_1.id,
            amount=Decimal("200.00"),
            status=r_status,
            reason=f"Refund {r_status.value}",
            created_at=in_day_1,
            updated_at=in_day_1,
        )
        for r_status in (
            RefundStatus.REQUESTED,
            RefundStatus.APPROVED,
            RefundStatus.PROCESSING,
            RefundStatus.FAILED,
            RefundStatus.REJECTED,
        )
    ]
    r_out = Refund(
        order_id=order.id,
        payment_id=p_succ_1.id,
        amount=Decimal("100.00"),
        status=RefundStatus.COMPLETED,
        reason="Old refund.",
        created_at=out_of_range,
        updated_at=out_of_range,
    )
    db_session.add_all([r_completed_in, r_usd, *r_excluded, r_out])
    db_session.commit()

    res = client.get(
        DASHBOARD_ENDPOINT,
        params={"start_date": "2026-12-05", "end_date": "2026-12-07"},
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()

    assert data["revenue_analytics"] == {
        "currency": "INR",
        "gross_successful_payments": "2000.00",
        "completed_refunds": "300.25",
        "net_revenue": "1699.75",
    }
    assert data["daily_trends"] == [
        {
            "date": "2026-12-05",
            "order_count": 1,
            "successful_payment_total": "1250.50",
        },
        {
            "date": "2026-12-06",
            "order_count": 0,
            "successful_payment_total": "749.50",
        },
        {
            "date": "2026-12-07",
            "order_count": 0,
            "successful_payment_total": "0.00",
        },
    ]


# --- Product Analytics & Snapshots Tests ---


def test_top_rented_products_ranking_exclusions_and_snapshots(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _admin_headers(
        db_session,
        email="prod.dash@leasyt.example",
        role_names=["super_admin"],
    )
    user = _create_customer(db_session, email="prod.cust@leasyt.example")
    category = _create_category(db_session)

    p1 = _create_product(
        db_session, category_id=category.id, name="Alpha Camera", slug="p1", sku="SKU-1", is_active=True
    )
    p2 = _create_product(
        db_session, category_id=category.id, name="Bravo Lens", slug="p2", sku="SKU-2", is_active=True
    )
    p3 = _create_product(
        db_session, category_id=category.id, name="Charlie Tripod", slug="p3", sku="SKU-3", is_active=False
    )
    p4 = _create_product(
        db_session, category_id=category.id, name="Delta Mic", slug="p4", sku="SKU-4", is_active=True
    )
    p5 = _create_product(
        db_session, category_id=category.id, name="Echo Light", slug="p5", sku="SKU-5", is_active=True
    )
    p6 = _create_product(
        db_session, category_id=category.id, name="Foxtrot Gimbal", slug="p6", sku="SKU-6", is_active=True
    )

    in_range = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)

    _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-TOP-1",
        status_value=OrderStatus.DELIVERED,
        created_at=in_range,
        items=[
            (p1.id, p1.name, p1.sku, 5),
            (p2.id, p2.name, p2.sku, 4),
            (None, "Archived Drone", "ARC-DRN-01", 6),
        ],
    )
    _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-TOP-2",
        status_value=OrderStatus.RETURNED,
        created_at=in_range,
        items=[
            (p3.id, p3.name, p3.sku, 4),
            (p4.id, p4.name, p4.sku, 3),
        ],
    )
    _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-TOP-3",
        status_value=OrderStatus.COMPLETED,
        created_at=in_range,
        items=[
            (p5.id, p5.name, p5.sku, 2),
            (p6.id, p6.name, p6.sku, 1),
        ],
    )

    for idx, excluded_status in enumerate(
        (
            OrderStatus.PENDING,
            OrderStatus.CONFIRMED,
            OrderStatus.PROCESSING,
            OrderStatus.READY_FOR_DELIVERY,
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.CANCELLATION_REQUESTED,
            OrderStatus.RETURN_REQUESTED,
            OrderStatus.CANCELLED,
        )
    ):
        _create_order(
            db_session,
            user_id=user.id,
            order_reference=f"ORD-EXCL-{idx}",
            status_value=excluded_status,
            created_at=in_range,
            items=[(p6.id, p6.name, p6.sku, 10)],
        )

    res = client.get(
        DASHBOARD_ENDPOINT,
        params={"start_date": "2026-12-10", "end_date": "2026-12-10"},
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()

    assert data["overview"]["total_products"] == 6
    assert data["overview"]["active_products"] == 5
    assert data["overview"]["inactive_products"] == 1

    assert data["top_rented_products"] == [
        {
            "product_id": None,
            "product_name": "Archived Drone",
            "total_quantity_rented": 6,
        },
        {
            "product_id": p1.id,
            "product_name": "Alpha Camera",
            "total_quantity_rented": 5,
        },
        {
            "product_id": p2.id,
            "product_name": "Bravo Lens",
            "total_quantity_rented": 4,
        },
        {
            "product_id": p3.id,
            "product_name": "Charlie Tripod",
            "total_quantity_rented": 4,
        },
        {
            "product_id": p4.id,
            "product_name": "Delta Mic",
            "total_quantity_rented": 3,
        },
    ]


# --- Inventory Analytics & Sensitive Data Protection Tests ---


def test_inventory_analytics_and_no_sensitive_data_exposed(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = _admin_headers(
        db_session,
        email="inv.dash@leasyt.example",
        role_names=["super_admin"],
    )
    user = _create_customer(
        db_session,
        full_name="Meera Krishnan",
        email="meera.secret@leasyt.example",
        phone="9876501234",
    )
    db_session.add(
        UserAddress(
            user_id=user.id,
            full_name="Meera Krishnan",
            phone="9876501234",
            address_line_1="12 Secret Villa Road",
            locality="Indiranagar",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560038",
            is_default=True,
        )
    )
    category = _create_category(db_session)
    p1 = _create_product(
        db_session, category_id=category.id, name="Cam 1", slug="cam-1", sku="SKU-C1"
    )
    p2 = _create_product(
        db_session, category_id=category.id, name="Cam 2", slug="cam-2", sku="SKU-C2"
    )
    wh1 = _create_warehouse(db_session, name="BLR Central", code="BLR-1")
    wh2 = _create_warehouse(db_session, name="BLR South", code="BLR-2")

    db_session.add_all(
        [
            Inventory(
                product_id=p1.id,
                warehouse_id=wh1.id,
                total_quantity=10,
                reserved_quantity=3,
            ),
            Inventory(
                product_id=p1.id,
                warehouse_id=wh2.id,
                total_quantity=5,
                reserved_quantity=1,
            ),
            Inventory(
                product_id=p2.id,
                warehouse_id=wh1.id,
                total_quantity=8,
                reserved_quantity=8,
            ),
        ]
    )
    in_range = datetime(2026, 12, 15, 9, 0, 0, tzinfo=timezone.utc)
    order = _create_order(
        db_session,
        user_id=user.id,
        order_reference="ORD-SEC-1",
        status_value=OrderStatus.COMPLETED,
        created_at=in_range,
    )
    payment = Payment(
        order_id=order.id,
        payment_method=DEFAULT_PAYMENT_METHOD,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("500.00"),
        currency="INR",
        provider="razorpay_secret_gateway",
        transaction_reference="txn_secret_999",
        created_at=in_range,
        updated_at=in_range,
    )
    db_session.add(payment)
    db_session.flush()
    db_session.add(
        Refund(
            order_id=order.id,
            payment_id=payment.id,
            amount=Decimal("50.00"),
            status=RefundStatus.COMPLETED,
            reason="Secret refund reason",
            external_reference="rfnd_secret_888",
            created_at=in_range,
            updated_at=in_range,
        )
    )
    db_session.commit()

    res = client.get(
        DASHBOARD_ENDPOINT,
        params={"start_date": "2026-12-15", "end_date": "2026-12-15"},
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()

    assert data["inventory_analytics"] == {
        "total_quantity": 23,
        "reserved_quantity": 12,
        "available_quantity": 11,
    }

    body = res.text
    for forbidden_value in (
        "password_hash",
        user.password_hash,
        "razorpay_secret_gateway",
        "txn_secret_999",
        "rfnd_secret_888",
        "meera.secret@leasyt.example",
        "9876501234",
        "12 Secret Villa Road",
        "Secret Recipient Name",
        "9998887776",
        "Secret Street 42",
    ):
        assert forbidden_value not in body