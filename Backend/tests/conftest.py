import pytest

from app.core.rate_limit import reset_rate_limits


@pytest.fixture(autouse=True)
def isolate_auth_rate_limits():
    reset_rate_limits()
    yield
    reset_rate_limits()
