from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from collections.abc import Generator
from types import SimpleNamespace

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import security
from app.database.base import Base
from app.database.connection import get_db

from app.api.v1.assistant import get_ai_settings_dep, get_rag_service
from app.core.assistant_rate_limit import InMemoryRateLimiter, get_rate_limiter
from app.main import app
from app.models import Order, OrderStatus, Payment, PaymentMethod, PaymentStatus, User
from app.models.customer_request import (
    CustomerRequest,
    CustomerRequestStatus,
    CustomerRequestType,
)
from app.models.payment import Refund, RefundStatus
from app.services.ai.intent_classifier import AssistantIntent

TEST_JWT_SECRET = "test-only-jwt-secret-key-for-leasyt-auth-tests-32bytes"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 30


@pytest.fixture()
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
    override_jwt_settings: SimpleNamespace,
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

DEFAULT_CUSTOMER_PASSWORD = "CustomerStrongPassword123!"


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
        json={"email": email, "password": password},
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@contextmanager
def _assistant_overrides() -> Iterator[None]:
    targets = (get_ai_settings_dep, get_rag_service, get_rate_limiter)
    sentinel = object()
    previous = {key: app.dependency_overrides.get(key, sentinel) for key in targets}

    enabled_ai_settings = get_ai_settings_dep().model_copy(
        update={"AI_ENABLED": True}
    )
    fresh_limiter = InMemoryRateLimiter(max_requests=100, window_seconds=60)

    app.dependency_overrides[get_ai_settings_dep] = lambda: enabled_ai_settings
    app.dependency_overrides[get_rag_service] = lambda: object()
    app.dependency_overrides[get_rate_limiter] = lambda: fresh_limiter

    try:
        yield
    finally:
        for key, original in previous.items():
            if original is sentinel:
                app.dependency_overrides.pop(key, None)
            else:
                app.dependency_overrides[key] = original


def _collect_dict_keys(payload: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(payload, dict):
        for key, value in payload.items():
            keys.add(key)
            keys.update(_collect_dict_keys(value))
    elif isinstance(payload, list):
        for item in payload:
            keys.update(_collect_dict_keys(item))
    return keys

def _get_user_by_email(db_session: Session, email: str) -> User:
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


def _create_order_record(
    db_session: Session,
    *,
    user: User,
    order_reference: str,
    status: OrderStatus = OrderStatus.PENDING,
    payment_method: PaymentMethod = PaymentMethod.UPI,
    estimated_total: Decimal = Decimal("1849.00"),
) -> Order:
    order = Order(
        order_reference=order_reference,
        user_id=user.id,
        status=status,
        payment_method=payment_method,
        rental_subtotal=Decimal("750.00"),
        discount_amount=Decimal("0.00"),
        delivery_fee=Decimal("99.00"),
        security_deposit=Decimal("1000.00"),
        estimated_total=estimated_total,
    )
    db_session.add(order)
    db_session.commit()
    db_session.refresh(order)
    return order


@pytest.mark.parametrize(
    "message",
    [
        "What is my payment status?",
        "Where is my refund?",
        "What is the status of my cancellation request?",
    ],
)
def test_assistant_customer_status_intents_require_authentication(
    client: TestClient,
    message: str,
) -> None:
    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": message},
        )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


def test_assistant_payment_status_returns_authenticated_customer_payments(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "payment.owner@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = _get_user_by_email(db_session, email)

    order = _create_order_record(
        db_session,
        user=user,
        order_reference="ORD-20261226-AAA11101",
        status=OrderStatus.CONFIRMED,
        payment_method=PaymentMethod.UPI,
    )
    payment = Payment(
        order_id=order.id,
        payment_method=PaymentMethod.UPI,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("1849.00"),
        currency="INR",
        provider="razorpay",
        transaction_reference="TXN-PRIVATE-001",
    )
    db_session.add(payment)
    db_session.commit()
    db_session.refresh(payment)

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": "What is my payment status?"},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.PAYMENT_STATUS.value
    assert body["status"] == "ok"
    assert body["grounded"] is True
    assert order.order_reference in body["answer"]
    assert "succeeded" in body["answer"].lower()

    payments = body["customer_data"]["payments"]
    assert len(payments) == 1
    assert payments[0]["id"] == payment.id
    assert payments[0]["order_id"] == order.id
    assert payments[0]["payment_method"] == PaymentMethod.UPI.value
    assert payments[0]["status"] == PaymentStatus.SUCCEEDED.value
    assert Decimal(payments[0]["amount"]) == Decimal("1849.00")
    assert payments[0]["currency"] == "INR"


def test_assistant_payment_status_does_not_assume_success_without_payment_record(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "payment.empty@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = _get_user_by_email(db_session, email)

    _create_order_record(
        db_session,
        user=user,
        order_reference="ORD-20261226-AAA11102",
        status=OrderStatus.CONFIRMED,
    )

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": "Did my payment succeed?"},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.PAYMENT_STATUS.value
    assert body["status"] == "no_results"
    assert body["grounded"] is False
    assert body["customer_data"]["payments"] == []
    assert "succeeded" not in body["answer"].lower()


def test_assistant_refund_status_returns_authenticated_customer_refunds(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "refund.owner@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = _get_user_by_email(db_session, email)

    order = _create_order_record(
        db_session,
        user=user,
        order_reference="ORD-20261226-BBB22201",
        status=OrderStatus.CANCELLED,
    )
    payment = Payment(
        order_id=order.id,
        payment_method=PaymentMethod.CARD,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("1849.00"),
        currency="INR",
    )
    db_session.add(payment)
    db_session.flush()

    refund = Refund(
        order_id=order.id,
        payment_id=payment.id,
        amount=Decimal("1000.00"),
        status=RefundStatus.COMPLETED,
        reason="Security deposit refund after inspection",
        external_reference="EXT-REF-PRIVATE-001",
    )
    db_session.add(refund)
    db_session.commit()
    db_session.refresh(refund)

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": "What is my refund status?"},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.REFUND_STATUS.value
    assert body["status"] == "ok"
    assert body["grounded"] is True
    assert order.order_reference in body["answer"]
    assert "completed" in body["answer"].lower()

    refunds = body["customer_data"]["refunds"]
    assert len(refunds) == 1
    assert refunds[0]["id"] == refund.id
    assert refunds[0]["order_id"] == order.id
    assert refunds[0]["payment_id"] == payment.id
    assert refunds[0]["status"] == RefundStatus.COMPLETED.value
    assert Decimal(refunds[0]["amount"]) == Decimal("1000.00")
    assert refunds[0]["reason"] == "Security deposit refund after inspection"


def test_assistant_refund_status_with_no_records_returns_no_results(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "refund.empty@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = _get_user_by_email(db_session, email)

    order = _create_order_record(
        db_session,
        user=user,
        order_reference="ORD-20261226-BBB22202",
        status=OrderStatus.CANCELLED,
    )
    approved_cancel = CustomerRequest(
        user_id=user.id,
        order_id=order.id,
        request_type=CustomerRequestType.CANCELLATION,
        status=CustomerRequestStatus.APPROVED,
        reason="Plans changed",
    )
    db_session.add(approved_cancel)
    db_session.commit()

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": "Where is my refund?"},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.REFUND_STATUS.value
    assert body["status"] == "no_results"
    assert body["grounded"] is False
    assert body["customer_data"]["refunds"] == []
    assert "completed" not in body["answer"].lower()


@pytest.mark.parametrize(
    ("request_type", "request_status", "extension_days", "message", "expected_phrase"),
    [
        (
            CustomerRequestType.CANCELLATION,
            CustomerRequestStatus.PENDING,
            None,
            "What is the status of my cancellation request?",
            "pending",
        ),
        (
            CustomerRequestType.RETURN,
            CustomerRequestStatus.APPROVED,
            None,
            "Has my return request been approved?",
            "approved",
        ),
        (
            CustomerRequestType.EXTENSION,
            CustomerRequestStatus.REJECTED,
            4,
            "Is my rental extension request pending?",
            "rejected",
        ),
    ],
)
def test_assistant_customer_request_status_supports_all_request_types(
    client: TestClient,
    db_session: Session,
    request_type: CustomerRequestType,
    request_status: CustomerRequestStatus,
    extension_days: int | None,
    message: str,
    expected_phrase: str,
) -> None:
    email = f"req.{request_type.value}@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = _get_user_by_email(db_session, email)

    order = _create_order_record(
        db_session,
        user=user,
        order_reference=f"ORD-20261226-CCC{request_type.value[:5].upper()}",
        status=OrderStatus.DELIVERED,
    )
    customer_request = CustomerRequest(
        user_id=user.id,
        order_id=order.id,
        request_type=request_type,
        status=request_status,
        reason="Customer requested update",
        requested_extension_days=extension_days,
        admin_response="Internal admin assessment",
    )
    db_session.add(customer_request)
    db_session.commit()
    db_session.refresh(customer_request)

    with _assistant_overrides():
        response = client.post(
            "/api/v1/assistant/turn",
            json={"message": message},
            headers=headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == AssistantIntent.CUSTOMER_REQUEST_STATUS.value
    assert body["status"] == "ok"
    assert body["grounded"] is True
    assert order.order_reference in body["answer"]
    assert customer_request.id in body["answer"]
    assert expected_phrase in body["answer"].lower()

    requests = body["customer_data"]["requests"]
    assert len(requests) == 1
    assert requests[0]["id"] == customer_request.id
    assert requests[0]["order_id"] == order.id
    assert requests[0]["request_type"] == request_type.value
    assert requests[0]["status"] == request_status.value
    assert requests[0]["requested_extension_days"] == extension_days


def test_assistant_payment_refund_and_request_isolate_other_customers(
    client: TestClient,
    db_session: Session,
) -> None:
    customer_b_email = "isolated.b@leasyt.example"
    _register_and_login_customer(
        client,
        full_name="Customer B",
        email=customer_b_email,
    )
    customer_b = _get_user_by_email(db_session, customer_b_email)
    order_b = _create_order_record(
        db_session,
        user=customer_b,
        order_reference="ORD-20261226-DDD44401",
        status=OrderStatus.DELIVERED,
    )
    payment_b = Payment(
        order_id=order_b.id,
        payment_method=PaymentMethod.CARD,
        status=PaymentStatus.SUCCEEDED,
        amount=Decimal("1849.00"),
        currency="INR",
    )
    db_session.add(payment_b)
    db_session.flush()

    refund_b = Refund(
        order_id=order_b.id,
        payment_id=payment_b.id,
        amount=Decimal("500.00"),
        status=RefundStatus.COMPLETED,
        reason="Customer B private refund reason",
    )
    request_b = CustomerRequest(
        user_id=customer_b.id,
        order_id=order_b.id,
        request_type=CustomerRequestType.RETURN,
        status=CustomerRequestStatus.APPROVED,
        reason="Customer B private return reason",
    )
    db_session.add_all([refund_b, request_b])
    db_session.commit()

    customer_a_headers = _register_and_login_customer(
        client,
        full_name="Customer A",
        email="isolated.a@leasyt.example",
    )

    checks = (
        ("What is my payment status?", AssistantIntent.PAYMENT_STATUS.value, "payments"),
        ("What is my refund status?", AssistantIntent.REFUND_STATUS.value, "refunds"),
        (
            "What happened to my submitted request?",
            AssistantIntent.CUSTOMER_REQUEST_STATUS.value,
            "requests",
        ),
    )

    with _assistant_overrides():
        for message, expected_intent, data_key in checks:
            response = client.post(
                "/api/v1/assistant/turn",
                json={"message": message},
                headers=customer_a_headers,
            )
            assert response.status_code == 200
            body = response.json()
            assert body["intent"] == expected_intent
            assert body["status"] == "no_results"
            assert body["grounded"] is False
            assert body["customer_data"][data_key] == []
            assert order_b.order_reference not in response.text
            assert "Customer B private" not in response.text


def test_assistant_approved_refund_and_request_do_not_claim_completion(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "approved.not.completed@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = _get_user_by_email(db_session, email)

    order = _create_order_record(
        db_session,
        user=user,
        order_reference="ORD-20261226-EEE55501",
        status=OrderStatus.CANCELLATION_REQUESTED,
    )
    refund = Refund(
        order_id=order.id,
        payment_id=None,
        amount=Decimal("1000.00"),
        status=RefundStatus.APPROVED,
        reason="Deposit refund approved",
    )
    cancellation_request = CustomerRequest(
        user_id=user.id,
        order_id=order.id,
        request_type=CustomerRequestType.CANCELLATION,
        status=CustomerRequestStatus.APPROVED,
        reason="Need to reschedule",
    )
    db_session.add_all([refund, cancellation_request])
    db_session.commit()

    with _assistant_overrides():
        refund_resp = client.post(
            "/api/v1/assistant/turn",
            json={"message": "Has my refund been processed?"},
            headers=headers,
        )
        request_resp = client.post(
            "/api/v1/assistant/turn",
            json={"message": "What is the status of my cancellation request?"},
            headers=headers,
        )

    assert refund_resp.status_code == 200
    refund_body = refund_resp.json()
    assert refund_body["customer_data"]["refunds"][0]["status"] == RefundStatus.APPROVED.value
    assert "approved" in refund_body["answer"].lower()
    assert "not yet processed or completed" in refund_body["answer"].lower()

    assert request_resp.status_code == 200
    request_body = request_resp.json()
    assert (
        request_body["customer_data"]["requests"][0]["status"]
        == CustomerRequestStatus.APPROVED.value
    )
    assert "approved" in request_body["answer"].lower()


def test_assistant_payment_refund_and_request_exclude_sensitive_fields(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "privacy.check@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = _get_user_by_email(db_session, email)

    secret_provider = "secret-gateway-provider"
    secret_txn_ref = "TXN-SECRET-987654"
    secret_external_ref = "EXT-REF-SECRET-321"
    secret_admin_note = "PRIVATE-ADMIN-NOTE-DO-NOT-EXPOSE"

    order = _create_order_record(
        db_session,
        user=user,
        order_reference="ORD-20261226-FFF66601",
        status=OrderStatus.DELIVERED,
    )
    payment = Payment(
        order_id=order.id,
        payment_method=PaymentMethod.PHONEPE,
        status=PaymentStatus.PENDING,
        amount=Decimal("1849.00"),
        currency="INR",
        provider=secret_provider,
        transaction_reference=secret_txn_ref,
    )
    db_session.add(payment)
    db_session.flush()

    refund = Refund(
        order_id=order.id,
        payment_id=payment.id,
        amount=Decimal("500.00"),
        status=RefundStatus.PROCESSING,
        reason="Partial adjustment",
        external_reference=secret_external_ref,
    )
    customer_request = CustomerRequest(
        user_id=user.id,
        order_id=order.id,
        request_type=CustomerRequestType.EXTENSION,
        status=CustomerRequestStatus.PENDING,
        reason="Need 3 more days",
        requested_extension_days=3,
        admin_response=secret_admin_note,
        reviewed_by_admin_id=None,
    )
    db_session.add_all([refund, customer_request])
    db_session.commit()

    forbidden_keys = {
        "provider",
        "transaction_reference",
        "external_reference",
        "admin_response",
        "reviewed_by_admin_id",
        "user_id",
    }

    with _assistant_overrides():
        for message in (
            "What is my payment status?",
            "What is my refund status?",
            "Is my rental extension request pending?",
        ):
            response = client.post(
                "/api/v1/assistant/turn",
                json={"message": message},
                headers=headers,
            )
            assert response.status_code == 200
            body = response.json()
            assert forbidden_keys.isdisjoint(_collect_dict_keys(body))
            assert secret_provider not in response.text
            assert secret_txn_ref not in response.text
            assert secret_external_ref not in response.text
            assert secret_admin_note not in response.text


@pytest.mark.parametrize(
    "message",
    [
        "Where is my security deposit?",
        "When will my security deposit be refunded?",
        "Has my security deposit been refunded?",
        "Was my cancellation approved?",
        "Check payment status for order ORD-20261226-AAA11101",
    ],
)
def test_personal_deposit_and_cancellation_queries_enforce_auth_and_inactive_403(
    client: TestClient,
    db_session: Session,
    message: str,
) -> None:
    with _assistant_overrides():
        unauth_resp = client.post(
            "/api/v1/assistant/turn",
            json={"message": message},
        )
        assert unauth_resp.status_code == 401
        assert unauth_resp.headers.get("www-authenticate") == "Bearer"

        email = "inactive.status@leasyt.example"
        headers = _register_and_login_customer(client, email=email)
        user = _get_user_by_email(db_session, email)
        user.is_active = False
        db_session.commit()

        inactive_resp = client.post(
            "/api/v1/assistant/turn",
            json={"message": message},
            headers=headers,
        )
        assert inactive_resp.status_code == 403
        assert inactive_resp.json()["detail"] == "User account is inactive."


def test_personal_deposit_status_does_not_fabricate_refund_from_order_estimate(
    client: TestClient,
    db_session: Session,
) -> None:
    email = "deposit.estimate.owner@leasyt.example"
    headers = _register_and_login_customer(client, email=email)
    user = _get_user_by_email(db_session, email)

    # Order carries listed security_deposit estimate, but no Payment or Refund was collected/issued.
    _create_order_record(
        db_session,
        user=user,
        order_reference="ORD-20261226-DEE11101",
        status=OrderStatus.CONFIRMED,
    )

    with _assistant_overrides():
        deposit_resp = client.post(
            "/api/v1/assistant/turn",
            json={"message": "When will my security deposit be refunded?"},
            headers=headers,
        )
        order_deposit_resp = client.post(
            "/api/v1/assistant/turn",
            json={"message": "Where is my security deposit for order ORD-20261226-DEE11101?"},
            headers=headers,
        )

    assert deposit_resp.status_code == 200
    deposit_body = deposit_resp.json()
    assert deposit_body["intent"] == AssistantIntent.REFUND_STATUS.value
    assert deposit_body["status"] == "no_results"
    assert deposit_body["grounded"] is False
    assert deposit_body["customer_data"]["refunds"] == []
    assert "no refund records" in deposit_body["answer"].lower() or "do not have any refund records" in deposit_body["answer"].lower()
    assert "collected" not in deposit_body["answer"].lower()

    assert order_deposit_resp.status_code == 200
    order_deposit_body = order_deposit_resp.json()
    assert order_deposit_body["intent"] == AssistantIntent.REFUND_STATUS.value
    assert order_deposit_body["status"] == "no_results"
    assert order_deposit_body["customer_data"]["refunds"] == []
    assert "ORD-20261226-DEE11101" in order_deposit_body["answer"]


def test_personal_cancellation_status_scoped_to_authenticated_customer(
    client: TestClient,
    db_session: Session,
) -> None:
    other_email = "cancel.other@leasyt.example"
    _register_and_login_customer(client, email=other_email)
    other_user = _get_user_by_email(db_session, other_email)
    other_order = _create_order_record(
        db_session,
        user=other_user,
        order_reference="ORD-20261226-BAD99901",
        status=OrderStatus.CANCELLED,
    )
    other_cancel = CustomerRequest(
        user_id=other_user.id,
        order_id=other_order.id,
        request_type=CustomerRequestType.CANCELLATION,
        status=CustomerRequestStatus.APPROVED,
        reason="Other customer private reason",
    )
    db_session.add(other_cancel)
    db_session.commit()

    owner_email = "cancel.owner@leasyt.example"
    owner_headers = _register_and_login_customer(client, email=owner_email)
    owner_user = _get_user_by_email(db_session, owner_email)
    owner_order = _create_order_record(
        db_session,
        user=owner_user,
        order_reference="ORD-20261226-FED88801",
        status=OrderStatus.CANCELLATION_REQUESTED,
    )
    owner_cancel = CustomerRequest(
        user_id=owner_user.id,
        order_id=owner_order.id,
        request_type=CustomerRequestType.CANCELLATION,
        status=CustomerRequestStatus.PENDING,
        reason="Plans postponed",
    )
    db_session.add(owner_cancel)
    db_session.commit()

    with _assistant_overrides():
        owner_resp = client.post(
            "/api/v1/assistant/turn",
            json={"message": "Was my cancellation approved?"},
            headers=owner_headers,
        )
        cross_order_resp = client.post(
            "/api/v1/assistant/turn",
            json={"message": f"Check cancellation status for order {other_order.order_reference}"},
            headers=owner_headers,
        )

    assert owner_resp.status_code == 200
    owner_body = owner_resp.json()
    assert owner_body["intent"] == AssistantIntent.CUSTOMER_REQUEST_STATUS.value
    assert owner_body["status"] == "ok"
    assert len(owner_body["customer_data"]["requests"]) == 1
    assert owner_body["customer_data"]["requests"][0]["status"] == CustomerRequestStatus.PENDING.value
    assert "pending review" in owner_body["answer"].lower()
    assert other_order.order_reference not in owner_resp.text
    assert "Other customer private" not in owner_resp.text

    assert cross_order_resp.status_code == 200
    cross_body = cross_order_resp.json()
    assert cross_body["intent"] == AssistantIntent.CUSTOMER_REQUEST_STATUS.value
    assert cross_body["status"] == "no_results"
    assert cross_body["customer_data"]["requests"] == []
    assert "could not find an order" in cross_body["answer"].lower()