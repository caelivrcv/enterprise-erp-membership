from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from erp.core.config import get_settings


class Base(DeclarativeBase):
    pass


engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    """One transaction per request, including its audit events; errors roll back."""
    with SessionLocal() as db:
        with db.begin():
            yield db
