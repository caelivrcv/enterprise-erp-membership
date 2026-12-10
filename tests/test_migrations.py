from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from erp.core.db import engine as app_engine


def test_clean_database_migration_round_trip(factory):
    # The shared autouse fixture has already validated and emptied only erp_test.
    config = Config("alembic.ini")
    command.downgrade(config, "base")
    factory.kw["bind"].dispose()
    app_engine.dispose()
    assert "sales_orders" not in inspect(factory.kw["bind"]).get_table_names()
    command.upgrade(config, "head")
    command.check(config)
    factory.kw["bind"].dispose()
    with factory() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0002"
    assert "sales_orders" in inspect(factory.kw["bind"]).get_table_names()
