from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core import security
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models import Category, Inventory, Product, User, Warehouse
from app.models.cart import Cart, CartItem, CartStatus

TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-auth-tests-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30
DEFAULT_CUSTOMER_PASSWORD = "CustomerStrongPassword123!"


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
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    try:
        yield session_factory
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

    previous_get_db = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous_get_db is not None:
            app.dependency_overrides[get_db] = previous_get_db
        else:
            app.dependency_overrides.pop(get_db, None)


def _register_and_login_customer(
    client: TestClient,
    *,
    full_name: str = "Aarav Sharma",
    email: str = "aarav.sharma@leasyt.example",
    password: str = DEFAULT_CUSTOMER_PASSWORD,
) -> dict[str, str]:
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
        },
    )
    assert register_response.status_code in (200, 201)

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_category(
    db_session: Session,
    *,
    name: str = "Cameras",
    slug: str = "cameras",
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
    category_id: str,
    name: str,
    slug: str,
    sku: str,
    daily_rental_price: Decimal = Decimal("499.50"),
    security_deposit: Decimal = Decimal("2000.00"),
    is_active: bool = True,
) -> Product:
    product = Product(
        category_id=category_id,
        name=name,
        slug=slug,
        sku=sku,
        daily_rental_price=daily_rental_price,
        security_deposit=security_deposit,
        is_active=is_active,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def _create_warehouse(
    db_session: Session,
    *,
    name: str = "Bengaluru Central",
    code: str = "BLR-CEN",
) -> Warehouse:
    warehouse = Warehouse(
        name=name,
        code=code,
        address="12 Industrial Layout",
        locality="Koramangala",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560034",
        is_active=True,
    )
    db_session.add(warehouse)
    db_session.commit()
    db_session.refresh(warehouse)
    return warehouse


def _create_inventory(
    db_session: Session,
    *,
    product_id: str,
    warehouse_id: str,
    total_quantity: int = 10,
    reserved_quantity: int = 2,
) -> Inventory:
    inventory = Inventory(
        product_id=product_id,
        warehouse_id=warehouse_id,
        total_quantity=total_quantity,
        reserved_quantity=reserved_quantity,
    )
    db_session.add(inventory)
    db_session.commit()
    db_session.refresh(inventory)
    return inventory


def _future_date(days: int = 1) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _past_date(days: int = 1) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def test_cart_endpoints_require_token(client: TestClient) -> None:
    assert client.get("/api/v1/cart").status_code == 401
    assert (
        client.post(
            "/api/v1/cart/items",
            json={
                "product_id": "prod-1",
                "rental_start_date": _future_date(1),
                "rental_duration_days": 3,
                "quantity": 1,
            },
        ).status_code
        == 401
    )
    assert (
        client.patch(
            "/api/v1/cart/items/item-1",
            json={"quantity": 2},
        ).status_code
        == 401
    )
    assert client.delete("/api/v1/cart/items/item-1").status_code == 401


def test_cart_endpoints_reject_invalid_token(client: TestClient) -> None:
    bad_headers = {"Authorization": "Bearer not-a-valid-jwt"}

    assert client.get("/api/v1/cart", headers=bad_headers).status_code == 401
    assert (
        client.post(
            "/api/v1/cart/items",
            json={
                "product_id": "prod-1",
                "rental_start_date": _future_date(1),
                "rental_duration_days": 3,
                "quantity": 1,
            },
            headers=bad_headers,
        ).status_code
        == 401
    )
    assert (
        client.patch(
            "/api/v1/cart/items/item-1",
            json={"quantity": 2},
            headers=bad_headers,
        ).status_code
        == 401
    )
    assert client.delete("/api/v1/cart/items/item-1", headers=bad_headers).status_code == 401


def test_inactive_customer_receives_403(client: TestClient, db_session: Session) -> None:
    email = "inactive.customer@leasyt.example"
    headers = _register_and_login_customer(client, email=email)

    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    user.is_active = False
    db_session.commit()

    assert client.get("/api/v1/cart", headers=headers).status_code == 403
    assert (
        client.post(
            "/api/v1/cart/items",
            json={
                "product_id": "prod-1",
                "rental_start_date": _future_date(1),
                "rental_duration_days": 3,
                "quantity": 1,
            },
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/v1/cart/items/item-1",
            json={"quantity": 2},
            headers=headers,
        ).status_code
        == 403
    )
    assert client.delete("/api/v1/cart/items/item-1", headers=headers).status_code == 403


def test_get_cart_creates_empty_active_cart_with_zero_totals(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="empty.cart@leasyt.example")

    response = client.get("/api/v1/cart", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "active"
    assert payload["items"] == []
    assert payload["item_count"] == 0
    assert Decimal(payload["rental_subtotal"]) == Decimal("0.00")
    assert Decimal(payload["security_deposit_total"]) == Decimal("0.00")
    assert Decimal(payload["estimated_total"]) == Decimal("0.00")
    assert payload["rental_subtotal"] == "0.00"
    assert payload["security_deposit_total"] == "0.00"
    assert payload["estimated_total"] == "0.00"

    persisted_carts = db_session.scalars(select(Cart)).all()
    assert len(persisted_carts) == 1
    assert persisted_carts[0].id == payload["id"]
    assert persisted_carts[0].status == CartStatus.ACTIVE


def test_get_cart_returns_existing_cart_isolated_per_customer_and_ordered(
    client: TestClient, db_session: Session
) -> None:
    headers_a = _register_and_login_customer(client, email="customer.a@leasyt.example")
    headers_b = _register_and_login_customer(client, email="customer.b@leasyt.example")

    category = _create_category(db_session)
    prod_beta = _create_product(
        db_session,
        category_id=category.id,
        name="Beta Lens",
        slug="beta-lens",
        sku="SKU-BETA",
        daily_rental_price=Decimal("200.00"),
        security_deposit=Decimal("500.00"),
    )
    prod_alpha = _create_product(
        db_session,
        category_id=category.id,
        name="Alpha Camera",
        slug="alpha-camera",
        sku="SKU-ALPHA",
        daily_rental_price=Decimal("100.25"),
        security_deposit=Decimal("300.50"),
    )

    resp_b = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": prod_beta.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=headers_b,
    )
    assert resp_b.status_code == 200

    client.post(
        "/api/v1/cart/items",
        json={
            "product_id": prod_beta.id,
            "rental_start_date": _future_date(5),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=headers_a,
    )
    client.post(
        "/api/v1/cart/items",
        json={
            "product_id": prod_beta.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 3,
            "quantity": 2,
        },
        headers=headers_a,
    )
    client.post(
        "/api/v1/cart/items",
        json={
            "product_id": prod_alpha.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 4,
            "quantity": 3,
        },
        headers=headers_a,
    )

    cart_a = client.get("/api/v1/cart", headers=headers_a).json()
    assert len(cart_a["items"]) == 3
    assert cart_a["item_count"] == 6
    assert [(i["rental_start_date"], i["product"]["name"]) for i in cart_a["items"]] == [
        (_future_date(2), "Alpha Camera"),
        (_future_date(2), "Beta Lens"),
        (_future_date(5), "Beta Lens"),
    ]
    assert cart_a["rental_subtotal"] == "2803.00"
    assert cart_a["security_deposit_total"] == "2401.50"
    assert cart_a["estimated_total"] == "5204.50"

    cart_b = client.get("/api/v1/cart", headers=headers_b).json()
    assert len(cart_b["items"]) == 1
    assert cart_b["item_count"] == 1
    assert cart_b["id"] != cart_a["id"]


def test_add_cart_item_success_and_does_not_mutate_inventory(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="add.success@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Sony A7 IV",
        slug="sony-a7-iv",
        sku="CAM-SONY-A7IV",
        daily_rental_price=Decimal("450.25"),
        security_deposit=Decimal("1500.10"),
    )
    warehouse = _create_warehouse(db_session)
    inventory = _create_inventory(
        db_session,
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=5,
        reserved_quantity=1,
    )

    response = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": f"  {product.id}  ",
            "rental_start_date": _future_date(3),
            "rental_duration_days": 4,
            "quantity": 2,
        },
        headers=headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "active"
    assert payload["item_count"] == 2
    assert len(payload["items"]) == 1

    item = payload["items"][0]
    assert item["product"] == {
        "id": product.id,
        "name": "Sony A7 IV",
        "slug": "sony-a7-iv",
        "daily_rental_price": "450.25",
        "security_deposit": "1500.10",
    }
    assert item["rental_start_date"] == _future_date(3)
    assert item["rental_duration_days"] == 4
    assert item["quantity"] == 2
    assert item["rental_subtotal"] == "3602.00"
    assert item["security_deposit_total"] == "3000.20"
    assert item["estimated_total"] == "6602.20"

    assert payload["rental_subtotal"] == "3602.00"
    assert payload["security_deposit_total"] == "3000.20"
    assert payload["estimated_total"] == "6602.20"

    db_session.expire_all()
    unchanged_inventory = db_session.scalar(
        select(Inventory).where(Inventory.id == inventory.id)
    )
    assert unchanged_inventory is not None
    assert unchanged_inventory.total_quantity == 5
    assert unchanged_inventory.reserved_quantity == 1


def test_add_cart_item_same_line_increments_and_different_date_or_duration_splits(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="add.merge@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Canon R5",
        slug="canon-r5",
        sku="CAM-CAN-R5",
    )

    start_d1 = _future_date(2)
    start_d2 = _future_date(4)

    r1 = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": start_d1,
            "rental_duration_days": 3,
            "quantity": 2,
        },
        headers=headers,
    )
    assert r1.status_code == 200
    assert len(r1.json()["items"]) == 1

    r2 = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": start_d1,
            "rental_duration_days": 3,
            "quantity": 3,
        },
        headers=headers,
    )
    assert r2.status_code == 200
    assert len(r2.json()["items"]) == 1
    assert r2.json()["items"][0]["quantity"] == 5

    r3 = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": start_d2,
            "rental_duration_days": 3,
            "quantity": 1,
        },
        headers=headers,
    )
    assert r3.status_code == 200
    assert len(r3.json()["items"]) == 2

    r4 = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": start_d1,
            "rental_duration_days": 5,
            "quantity": 1,
        },
        headers=headers,
    )
    assert r4.status_code == 200
    assert len(r4.json()["items"]) == 3
    assert r4.json()["item_count"] == 7


def test_add_cart_item_merge_exceeding_10_returns_422_and_preserves_quantity(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="add.overflow@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="DJI Mavic 3",
        slug="dji-mavic-3",
        sku="DRN-DJI-M3",
    )
    start_date = _future_date(2)

    assert (
        client.post(
            "/api/v1/cart/items",
            json={
                "product_id": product.id,
                "rental_start_date": start_date,
                "rental_duration_days": 2,
                "quantity": 7,
            },
            headers=headers,
        ).status_code
        == 200
    )

    overflow_resp = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": start_date,
            "rental_duration_days": 2,
            "quantity": 4,
        },
        headers=headers,
    )
    assert overflow_resp.status_code == 422

    db_session.expire_all()
    persisted_item = db_session.scalar(select(CartItem))
    assert persisted_item is not None
    assert persisted_item.quantity == 7


@pytest.mark.parametrize(
    "bad_fields",
    [
        {"quantity": 0},
        {"quantity": 11},
        {"quantity": True},
        {"rental_duration_days": 0},
        {"rental_duration_days": 31},
        {"rental_duration_days": False},
        {"rental_start_date": _past_date(1)},
        {"product_id": "   "},
        {"daily_rental_price": "1.00"},
        {"security_deposit": "1.00"},
        {"estimated_total": "1.00"},
        {"cart_id": "cart-123"},
        {"user_id": "user-123"},
    ],
)
def test_add_cart_item_invalid_or_forbidden_fields_return_422(
    client: TestClient,
    db_session: Session,
    bad_fields: dict[str, object],
) -> None:
    headers = _register_and_login_customer(
        client,
        email=f"add.invalid.{abs(hash(str(bad_fields)))}@leasyt.example",
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Valid Product",
        slug="valid-product",
        sku="SKU-VALID-1",
    )

    payload: dict[str, object] = {
        "product_id": product.id,
        "rental_start_date": _future_date(2),
        "rental_duration_days": 3,
        "quantity": 1,
    }
    payload.update(bad_fields)

    response = client.post("/api/v1/cart/items", json=payload, headers=headers)

    assert response.status_code == 422
    assert db_session.scalar(select(CartItem)) is None


def test_add_cart_item_missing_or_inactive_product_or_category_returns_404(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="add.notfound@leasyt.example")
    active_cat = _create_category(db_session, name="Active Cat", slug="active-cat", is_active=True)
    inactive_cat = _create_category(
        db_session, name="Inactive Cat", slug="inactive-cat", is_active=False
    )

    inactive_product = _create_product(
        db_session,
        category_id=active_cat.id,
        name="Inactive Prod",
        slug="inactive-prod",
        sku="SKU-INA-P",
        is_active=False,
    )
    prod_in_inactive_cat = _create_product(
        db_session,
        category_id=inactive_cat.id,
        name="Cat Inactive Prod",
        slug="cat-inactive-prod",
        sku="SKU-INA-C",
        is_active=True,
    )

    for product_id in ("nonexistent-product-id", inactive_product.id, prod_in_inactive_cat.id):
        resp = client.post(
            "/api/v1/cart/items",
            json={
                "product_id": product_id,
                "rental_start_date": _future_date(2),
                "rental_duration_days": 2,
                "quantity": 1,
            },
            headers=headers,
        )
        assert resp.status_code == 404

    assert db_session.scalar(select(CartItem)) is None


def test_cart_lifecycle_creates_new_active_carts_and_preserves_converted_carts(
    client: TestClient, db_session: Session
) -> None:
    email = "cart.lifecycle@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="GoPro 12",
        slug="gopro-12",
        sku="SKU-GP-12",
    )
    item_payload = {
        "product_id": product.id,
        "rental_start_date": _future_date(2),
        "rental_duration_days": 2,
        "quantity": 1,
    }

    first_add_resp = client.post(
        "/api/v1/cart/items",
        json=item_payload,
        headers=headers,
    )
    assert first_add_resp.status_code == 200
    first_cart_data = first_add_resp.json()
    assert first_cart_data["status"] == CartStatus.ACTIVE.value
    assert len(first_cart_data["items"]) == 1
    first_cart_id = first_cart_data["id"]
    first_item_id = first_cart_data["items"][0]["id"]

    first_cart = db_session.scalar(
        select(Cart).where(Cart.id == first_cart_id, Cart.user_id == user.id)
    )
    assert first_cart is not None
    first_cart.status = CartStatus.CONVERTED
    db_session.commit()

    second_get_resp = client.get("/api/v1/cart", headers=headers)
    assert second_get_resp.status_code == 200
    second_get_data = second_get_resp.json()
    second_cart_id = second_get_data["id"]
    assert second_cart_id != first_cart_id
    assert second_get_data["status"] == CartStatus.ACTIVE.value
    assert second_get_data["items"] == []

    second_add_resp = client.post(
        "/api/v1/cart/items",
        json=item_payload,
        headers=headers,
    )
    assert second_add_resp.status_code == 200
    second_add_data = second_add_resp.json()
    assert second_add_data["id"] == second_cart_id
    assert second_add_data["id"] != first_cart_id
    assert second_add_data["status"] == CartStatus.ACTIVE.value
    assert len(second_add_data["items"]) == 1
    second_item_id = second_add_data["items"][0]["id"]
    assert second_item_id != first_item_id

    second_cart = db_session.scalar(
        select(Cart).where(Cart.id == second_cart_id, Cart.user_id == user.id)
    )
    assert second_cart is not None
    second_cart.status = CartStatus.CONVERTED
    db_session.commit()

    third_get_resp = client.get("/api/v1/cart", headers=headers)
    assert third_get_resp.status_code == 200
    third_get_data = third_get_resp.json()
    third_cart_id = third_get_data["id"]
    assert third_cart_id not in {first_cart_id, second_cart_id}
    assert third_get_data["status"] == CartStatus.ACTIVE.value
    assert third_get_data["items"] == []

    db_session.expire_all()
    customer_carts = db_session.scalars(
        select(Cart).where(Cart.user_id == user.id)
    ).all()
    assert len(customer_carts) == 3

    carts_by_id = {cart.id: cart for cart in customer_carts}
    assert set(carts_by_id.keys()) == {first_cart_id, second_cart_id, third_cart_id}
    assert carts_by_id[first_cart_id].status == CartStatus.CONVERTED
    assert carts_by_id[second_cart_id].status == CartStatus.CONVERTED
    assert carts_by_id[third_cart_id].status == CartStatus.ACTIVE

    persisted_first_item = db_session.scalar(
        select(CartItem).where(CartItem.id == first_item_id)
    )
    persisted_second_item = db_session.scalar(
        select(CartItem).where(CartItem.id == second_item_id)
    )
    assert persisted_first_item is not None
    assert persisted_first_item.cart_id == first_cart_id
    assert persisted_second_item is not None
    assert persisted_second_item.cart_id == second_cart_id

def test_database_rejects_multiple_active_carts_for_same_customer(
    client: TestClient, db_session: Session
) -> None:
    email = "duplicate.active@leasyt.example"
    _register_and_login_customer(client, email=email)
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    first_cart = Cart(user_id=user.id, status=CartStatus.ACTIVE)
    db_session.add(first_cart)
    db_session.commit()
    first_cart_id = first_cart.id

    second_cart = Cart(user_id=user.id, status=CartStatus.ACTIVE)
    db_session.add(second_cart)
    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()
    db_session.expire_all()

    customer_carts = db_session.scalars(
        select(Cart).where(Cart.user_id == user.id)
    ).all()
    assert len(customer_carts) == 1
    assert customer_carts[0].id == first_cart_id
    assert customer_carts[0].status == CartStatus.ACTIVE


def test_update_cart_item_fields_and_totals(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="patch.fields@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="FX3",
        slug="fx3",
        sku="SKU-FX3",
        daily_rental_price=Decimal("300.00"),
        security_deposit=Decimal("1000.00"),
    )

    add_resp = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=headers,
    )
    item_id = add_resp.json()["items"][0]["id"]

    r1 = client.patch(
        f"/api/v1/cart/items/{item_id}",
        json={"quantity": 3},
        headers=headers,
    )
    assert r1.status_code == 200
    assert r1.json()["items"][0]["quantity"] == 3

    new_date = _future_date(5)
    r2 = client.patch(
        f"/api/v1/cart/items/{item_id}",
        json={"rental_start_date": new_date},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["items"][0]["rental_start_date"] == new_date

    r3 = client.patch(
        f"/api/v1/cart/items/{item_id}",
        json={"rental_duration_days": 4},
        headers=headers,
    )
    assert r3.status_code == 200
    assert r3.json()["items"][0]["rental_duration_days"] == 4

    final_date = _future_date(7)
    r4 = client.patch(
        f"/api/v1/cart/items/{item_id}",
        json={
            "quantity": 2,
            "rental_start_date": final_date,
            "rental_duration_days": 5,
        },
        headers=headers,
    )
    assert r4.status_code == 200
    payload = r4.json()
    assert payload["item_count"] == 2
    assert payload["rental_subtotal"] == "3000.00"
    assert payload["security_deposit_total"] == "2000.00"
    assert payload["estimated_total"] == "5000.00"


@pytest.mark.parametrize(
    "empty_or_null_patch",
    [
        {},
        {"quantity": None},
        {"rental_start_date": None},
        {"rental_duration_days": None},
        {"quantity": 4, "rental_start_date": None},
        {"quantity": 4, "rental_duration_days": None},
    ],
)
def test_update_cart_item_empty_or_null_payload_returns_422_and_preserves_state(
    client: TestClient,
    db_session: Session,
    empty_or_null_patch: dict[str, object],
) -> None:
    headers = _register_and_login_customer(
        client,
        email=f"patch.null.{abs(hash(str(empty_or_null_patch)))}@leasyt.example",
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Lens 35mm",
        slug="lens-35mm",
        sku="SKU-L35",
    )
    start_date = _future_date(3)
    add_resp = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": start_date,
            "rental_duration_days": 3,
            "quantity": 2,
        },
        headers=headers,
    )
    item_id = add_resp.json()["items"][0]["id"]

    resp = client.patch(
        f"/api/v1/cart/items/{item_id}",
        json=empty_or_null_patch,
        headers=headers,
    )
    assert resp.status_code == 422

    db_session.expire_all()
    item = db_session.scalar(select(CartItem).where(CartItem.id == item_id))
    assert item is not None
    assert item.quantity == 2
    assert item.rental_duration_days == 3
    assert item.rental_start_date.isoformat() == start_date


@pytest.mark.parametrize(
    "bad_patch",
    [
        {"quantity": 0},
        {"quantity": 11},
        {"quantity": True},
        {"rental_duration_days": 0},
        {"rental_duration_days": 31},
        {"rental_duration_days": False},
        {"rental_start_date": _past_date(1)},
        {"product_id": "other-prod"},
        {"daily_rental_price": "1.00"},
        {"security_deposit": "1.00"},
        {"estimated_total": "1.00"},
        {"cart_id": "other-cart"},
        {"user_id": "other-user"},
    ],
)
def test_update_cart_item_invalid_payload_returns_422_and_preserves_state(
    client: TestClient,
    db_session: Session,
    bad_patch: dict[str, object],
) -> None:
    headers = _register_and_login_customer(
        client,
        email=f"patch.invalid.{abs(hash(str(bad_patch)))}@leasyt.example",
    )
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Lens 50mm",
        slug="lens-50mm",
        sku="SKU-L50",
    )
    start_date = _future_date(3)
    add_resp = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": start_date,
            "rental_duration_days": 3,
            "quantity": 2,
        },
        headers=headers,
    )
    item_id = add_resp.json()["items"][0]["id"]

    resp = client.patch(f"/api/v1/cart/items/{item_id}", json=bad_patch, headers=headers)
    assert resp.status_code == 422

    db_session.expire_all()
    item = db_session.scalar(select(CartItem).where(CartItem.id == item_id))
    assert item is not None
    assert item.quantity == 2
    assert item.rental_duration_days == 3
    assert item.rental_start_date.isoformat() == start_date


def test_update_cart_item_not_found_and_ownership_isolation_return_404(
    client: TestClient, db_session: Session
) -> None:
    headers_a = _register_and_login_customer(client, email="patch.owner@leasyt.example")
    headers_b = _register_and_login_customer(client, email="patch.other@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Mic Kit",
        slug="mic-kit",
        sku="SKU-MIC",
    )
    item_id = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 2,
            "quantity": 2,
        },
        headers=headers_a,
    ).json()["items"][0]["id"]

    assert (
        client.patch(
            "/api/v1/cart/items/nonexistent-item-id",
            json={"quantity": 1},
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/cart/items/{item_id}",
            json={"quantity": 1},
            headers=headers_b,
        ).status_code
        == 404
    )

    db_session.expire_all()
    item = db_session.scalar(select(CartItem).where(CartItem.id == item_id))
    assert item is not None
    assert item.quantity == 2


def test_update_cart_item_collision_returns_409_without_modifying_items(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="patch.collision@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Tripod",
        slug="tripod",
        sku="SKU-TRI",
    )
    d1 = _future_date(2)
    d2 = _future_date(4)

    client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": d1,
            "rental_duration_days": 3,
            "quantity": 2,
        },
        headers=headers,
    )
    cart_resp = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": d2,
            "rental_duration_days": 3,
            "quantity": 4,
        },
        headers=headers,
    ).json()

    item_1 = next(i for i in cart_resp["items"] if i["rental_start_date"] == d1)
    item_2 = next(i for i in cart_resp["items"] if i["rental_start_date"] == d2)

    collision_resp = client.patch(
        f"/api/v1/cart/items/{item_2['id']}",
        json={"rental_start_date": d1, "quantity": 5},
        headers=headers,
    )
    assert collision_resp.status_code == 409

    db_session.expire_all()
    persisted_1 = db_session.scalar(select(CartItem).where(CartItem.id == item_1["id"]))
    persisted_2 = db_session.scalar(select(CartItem).where(CartItem.id == item_2["id"]))
    assert persisted_1 is not None and persisted_1.quantity == 2
    assert persisted_2 is not None
    assert persisted_2.rental_start_date.isoformat() == d2
    assert persisted_2.quantity == 4


def test_update_converted_cart_item_returns_409(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="patch.converted@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Gimbal",
        slug="gimbal",
        sku="SKU-GMB",
    )
    item_id = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=headers,
    ).json()["items"][0]["id"]

    cart = db_session.scalar(select(Cart))
    assert cart is not None
    cart.status = CartStatus.CONVERTED
    db_session.commit()

    resp = client.patch(
        f"/api/v1/cart/items/{item_id}",
        json={"quantity": 3},
        headers=headers,
    )
    assert resp.status_code == 409

    db_session.expire_all()
    item = db_session.scalar(select(CartItem).where(CartItem.id == item_id))
    assert item is not None and item.quantity == 1


def test_delete_cart_item_success_keeps_cart_and_other_items(
    client: TestClient, db_session: Session
) -> None:
    headers = _register_and_login_customer(client, email="delete.success@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Light Panel",
        slug="light-panel",
        sku="SKU-LGT",
    )
    client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=headers,
    )
    cart_data = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": _future_date(4),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=headers,
    ).json()

    item_1_id = cart_data["items"][0]["id"]
    item_2_id = cart_data["items"][1]["id"]

    del_1 = client.delete(f"/api/v1/cart/items/{item_1_id}", headers=headers)
    assert del_1.status_code == 204
    assert del_1.content == b""

    remaining_cart = client.get("/api/v1/cart", headers=headers).json()
    assert [i["id"] for i in remaining_cart["items"]] == [item_2_id]

    del_2 = client.delete(f"/api/v1/cart/items/{item_2_id}", headers=headers)
    assert del_2.status_code == 204
    assert del_2.content == b""

    persisted_cart = db_session.scalar(select(Cart).where(Cart.id == cart_data["id"]))
    assert persisted_cart is not None
    assert persisted_cart.status == CartStatus.ACTIVE
    assert db_session.scalars(select(CartItem)).all() == []


def test_delete_cart_item_missing_other_customer_and_converted_cart(
    client: TestClient, db_session: Session
) -> None:
    headers_a = _register_and_login_customer(client, email="delete.owner@leasyt.example")
    headers_b = _register_and_login_customer(client, email="delete.other@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Monitor",
        slug="monitor",
        sku="SKU-MON",
    )
    item_id = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=headers_a,
    ).json()["items"][0]["id"]

    assert (
        client.delete("/api/v1/cart/items/nonexistent-id", headers=headers_a).status_code == 404
    )
    assert (
        client.delete(f"/api/v1/cart/items/{item_id}", headers=headers_b).status_code == 404
    )

    cart = db_session.scalar(select(Cart))
    assert cart is not None
    cart.status = CartStatus.CONVERTED
    db_session.commit()

    assert (
        client.delete(f"/api/v1/cart/items/{item_id}", headers=headers_a).status_code == 409
    )
    assert db_session.scalar(select(CartItem).where(CartItem.id == item_id)) is not None


def test_cart_database_integrity_error_rolls_back_safely(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _register_and_login_customer(client, email="cart.db.error@leasyt.example")
    category = _create_category(db_session)
    product = _create_product(
        db_session,
        category_id=category.id,
        name="Slider",
        slug="slider",
        sku="SKU-SLD",
    )
    assert client.get("/api/v1/cart", headers=headers).status_code == 200

    original_commit = Session.commit

    def _commit_with_error(self: Session) -> None:
        if any(isinstance(obj, CartItem) for obj in self.new):
            raise IntegrityError(
                "INSERT INTO cart_items ...",
                {},
                Exception("FOREIGN KEY constraint failed"),
            )
        original_commit(self)

    monkeypatch.setattr(Session, "commit", _commit_with_error)

    resp = client.post(
        "/api/v1/cart/items",
        json={
            "product_id": product.id,
            "rental_start_date": _future_date(2),
            "rental_duration_days": 2,
            "quantity": 1,
        },
        headers=headers,
    )

    assert resp.status_code == 500
    detail = resp.json()["detail"]
    assert "INSERT INTO" not in detail
    assert "FOREIGN KEY" not in detail
    assert db_session.scalar(select(CartItem)) is None
