"""Connection checks performed before any migration or destructive test cleanup."""

from sqlalchemy.engine import make_url


def validate_test_database(development_url: str, test_url: str):
    if not development_url or not test_url:
        raise RuntimeError("Provide distinct development and test database URLs before running pytest")
    development = make_url(development_url)
    target = make_url(test_url)
    overrides = {"dbname", "database", "service", "servicefile"}
    for url in (development, target):
        if overrides.intersection(key.lower() for key in url.query):
            raise RuntimeError(
                "Database URL query parameters must not override its database or server identity"
            )
        if (url.host and {"host", "hostaddr"}.intersection(url.query)) or (url.port and "port" in url.query):
            raise RuntimeError("Database URL must specify each host and port in only one place")
    if target.drivername in {"postgres", "postgresql"}:
        target = target.set(drivername="postgresql+psycopg")
    if target.drivername != "postgresql+psycopg" or not (target.database or "").endswith("_test"):
        raise RuntimeError("Test database must use psycopg/PostgreSQL and its name must end in _test")
    # Fail closed even when different host spellings, ports or credentials are used.
    # Two distinct servers with equal database names also require different names for this suite.
    if target.database == development.database:
        raise RuntimeError("Refusing to test a database with the development database's name")
    return target
