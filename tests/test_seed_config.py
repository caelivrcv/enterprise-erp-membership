import secrets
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
    monkeypatch.setenv("ERP_DEMO_PASSWORD", secrets.token_urlsafe(24))
    with factory.begin() as db:
        seed.seed_demo(db)
    with factory.begin() as db:
        seed.seed_demo(db)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Organization)) == 2
        assert db.scalar(select(func.count()).select_from(User)) == 9
        assert db.scalar(select(func.count()).select_from(Order)) == 8
        assert db.scalar(select(func.count()).select_from(Order).where(Order.status == "confirmed")) == 2


@pytest.mark.parametrize("supplied", [None, "short", "x" * 201, " " + "x" * 20])
def test_seed_requires_explicit_valid_local_password(factory, monkeypatch, supplied):
    monkeypatch.setattr(seed, "get_settings", lambda: SimpleNamespace(environment="development"))
    monkeypatch.delenv("ERP_DEMO_PASSWORD", raising=False)
    if supplied is not None:
        monkeypatch.setenv("ERP_DEMO_PASSWORD", supplied)
    with pytest.raises(DomainError, match="ERP_DEMO_PASSWORD"):
        with factory.begin() as db:
            seed.seed_demo(db)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0


def test_demo_password_rotation_authentication_and_session_revocation(factory, monkeypatch, capsys):
    from erp.platform.models import LoginSession
    from erp.platform.security import digest, login, verify_password

    monkeypatch.setattr(seed, "get_settings", lambda: SimpleNamespace(environment="development"))
    first, second = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    monkeypatch.setenv("ERP_DEMO_PASSWORD", first)
    with factory.begin() as db:
        seed.seed_demo(db)
        token, _ = login(db, "admin@demo.example", first, 1)
    monkeypatch.setenv("ERP_DEMO_PASSWORD", second)
    with factory.begin() as db:
        seed.reset_demo_passwords(db)
    with factory.begin() as db:
        user = db.scalar(select(User).where(User.email == "admin@demo.example"))
        assert verify_password(user.password_hash, second) and not verify_password(user.password_hash, first)
        assert db.get(LoginSession, digest(token)) is None
        assert login(db, "admin@demo.example", second, 1)
    output = capsys.readouterr().out
    assert first not in output and second not in output


def test_demo_rotation_is_forbidden_in_production(factory, monkeypatch):
    monkeypatch.setattr(seed, "get_settings", lambda: SimpleNamespace(environment="production"))
    monkeypatch.setenv("ERP_DEMO_PASSWORD", secrets.token_urlsafe(24))
    with pytest.raises(DomainError, match="only in development"):
        with factory.begin() as db:
            seed.reset_demo_passwords(db)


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
