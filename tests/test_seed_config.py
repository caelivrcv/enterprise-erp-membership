from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from erp import seed
from erp.commerce.models import Order
from erp.core.config import Settings
from erp.core.errors import DomainError
from erp.platform.models import Organization, User


@pytest.mark.parametrize("environment", ["test", "production"])
def test_demo_seed_refuses_non_development(factory, monkeypatch, environment):
    monkeypatch.setattr(seed, "get_settings", lambda: SimpleNamespace(environment=environment))
    with pytest.raises(DomainError, match="only in development"):
        with factory.begin() as db:
            seed.seed_demo(db)


def test_seed_is_atomic_repeatable_and_contains_connected_workflows(factory, monkeypatch):
    # Override only the seed's environment check; writes still use the isolated test fixture.
    monkeypatch.setattr(seed, "get_settings", lambda: SimpleNamespace(environment="development"))
    with factory.begin() as db:
        seed.seed_demo(db)
    with factory.begin() as db:
        seed.seed_demo(db)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Organization)) == 2
        assert db.scalar(select(func.count()).select_from(User)) == 9
        assert db.scalar(select(func.count()).select_from(Order)) == 8
        assert db.scalar(select(func.count()).select_from(Order).where(Order.status == "confirmed")) == 2


@pytest.mark.parametrize(
    "override",
    [
        {"environment": "invalid"},
        {"database_url": "sqlite:///unsupported.db"},
        {"environment": "production", "cookie_secure": False},
    ],
)
def test_runtime_configuration_rejects_unsupported_or_insecure_options(override):
    settings = Settings(database_url="postgresql+psycopg://local@localhost/config_test", _env_file=None)
    for key, value in override.items():
        setattr(settings, key, value)
    with pytest.raises(ValueError):
        settings.validate_runtime()
