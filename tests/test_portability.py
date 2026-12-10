import pytest

from erp.core.config import Settings
from tests.db_safety import validate_test_database


@pytest.mark.parametrize("scheme", ["postgres://", "postgresql://", "postgresql+psycopg://"])
def test_database_url_alias_and_driver(scheme, monkeypatch):
    monkeypatch.delenv("ERP_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", scheme + "local@localhost/portable_dev")
    assert Settings(_env_file=None).database_url == "postgresql+psycopg://local@localhost/portable_dev"


def test_database_url_environment_precedes_dotenv(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text("ERP_DATABASE_URL=postgresql://local@localhost/from_file", encoding="utf-8")
    monkeypatch.delenv("ERP_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://local@localhost/from_environment")
    assert Settings(_env_file=path).database_url.endswith("/from_environment")


def test_erp_database_name_wins_in_same_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://local@localhost/plain")
    monkeypatch.setenv("ERP_DATABASE_URL", "postgresql://local@localhost/prefixed")
    assert Settings(_env_file=None).database_url.endswith("/prefixed")


@pytest.mark.parametrize(
    "development,test",
    [
        ("postgresql://local@localhost/erp_test", "postgresql://other@127.0.0.1:5432/erp_test"),
        ("postgresql://local@localhost/erp_dev", "postgresql://local@localhost/erp_dev"),
        ("postgresql://local@localhost/erp_dev", "sqlite:///erp_test"),
        ("postgresql://local@localhost/erp_dev", "postgresql://local@localhost/erp_test?dbname=erp_dev"),
        ("postgresql://local@localhost/erp_dev", "postgresql://local@localhost/erp_test?service=production"),
        ("", "postgresql://local@localhost/erp_test"),
        ("postgresql://local@localhost/erp_dev?dbname=erp_test", "postgresql://local@localhost/erp_test"),
        ("postgresql://local@localhost/erp_dev", "postgresql://local@localhost/erp_test?host=elsewhere"),
        ("postgresql://local@localhost/erp_dev", "postgresql://local@localhost:5432/erp_test?port=5433"),
    ],
)
def test_destructive_test_guard_fails_closed(development, test):
    with pytest.raises(RuntimeError):
        validate_test_database(development, test)


def test_separate_test_database_is_accepted():
    target = validate_test_database(
        "postgresql://local@localhost/erp_dev", "postgresql://local@localhost/erp_test"
    )
    assert target.drivername == "postgresql+psycopg" and target.database == "erp_test"


def test_unix_socket_test_database_is_accepted():
    target = validate_test_database(
        "postgresql+psycopg://local@/erp_dev?host=/home/local/pgsocket&port=55432",
        "postgresql+psycopg://local@/erp_test?host=/home/local/pgsocket&port=55432",
    )
    assert target.database == "erp_test" and target.query["host"] == "/home/local/pgsocket"
