"""Real PostgreSQL integration fixtures; never connect test cleanup to development data."""

import os
import secrets

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from erp.core.config import Settings
from tests.db_safety import validate_test_database

development_url = Settings().database_url
dotenv = dotenv_values(".env")
test_url = (
    os.environ.get("ERP_TEST_DATABASE_URL")
    or os.environ.get("TEST_DATABASE_URL")
    or dotenv.get("ERP_TEST_DATABASE_URL")
    or dotenv.get("TEST_DATABASE_URL")
)
test_target = validate_test_database(development_url, test_url)
test_url = test_target.render_as_string(hide_password=False)
os.environ["ERP_DATABASE_URL"] = test_url
os.environ["ERP_ENVIRONMENT"] = "test"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from erp import catalog  # noqa: E402
from erp import schemas as s  # noqa: E402
from erp.core.db import Base  # noqa: E402
from erp.main import app  # noqa: E402
from erp.platform.models import Organization, OrganizationUser, User  # noqa: E402
from erp.platform.security import Actor, hasher  # noqa: E402

PASSWORD = secrets.token_urlsafe(24)


@pytest.fixture(scope="session")
def factory():
    engine = create_engine(test_url, pool_pre_ping=True, pool_size=8, max_overflow=4)
    with engine.connect() as connection:
        if connection.scalar(text("SELECT current_database()")) != test_target.database:
            raise RuntimeError("Connected PostgreSQL database does not match the validated test URL")
    command.upgrade(Config("alembic.ini"), "head")
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(factory):
    # TRUNCATE bypasses append-only triggers, exclusively in the validated isolated test DB.
    tables = ", ".join('"' + table + '"' for table in Base.metadata.tables)
    with factory().bind.begin() as connection:
        connection.execute(text("TRUNCATE TABLE " + tables + " CASCADE"))


@pytest.fixture(scope="session")
def encoded_password():
    return hasher.hash(PASSWORD)


@pytest.fixture
def data(factory, encoded_password):
    with factory.begin() as db:
        orgs = [Organization(name="Test Harbor"), Organization(name="Test Sierra")]
        db.add_all(orgs)
        db.flush()
        users = {}
        for handle, role in [
            ("admin", "organization_admin"),
            ("other", "organization_admin"),
            ("employee", "employee"),
            ("member", "member"),
            ("supervisor", "attendance_supervisor"),
        ]:
            user = User(email=handle + "@test.example", name=handle.title(), password_hash=encoded_password)
            db.add(user)
            db.flush()
            db.add(
                OrganizationUser(org_id=orgs[1 if handle == "other" else 0].id, user_id=user.id, role=role)
            )
            users[handle] = user
        db.flush()
        actor = Actor(users["admin"].id, orgs[0].id, "organization_admin")
        other = Actor(users["other"].id, orgs[1].id, "organization_admin")
        dep = catalog.create(db, actor, "departments", s.Named(name="Operations"))
        pos = catalog.create(db, actor, "positions", s.Named(name="Analyst"))
        shift = catalog.create(
            db,
            actor,
            "shifts",
            s.ShiftCreate(
                name="Day", starts_at="09:00", scheduled_minutes=540, break_minutes=60, grace_minutes=5
            ),
        )
        employee = catalog.create(
            db,
            actor,
            "employees",
            s.EmployeeCreate(
                code="EMP-1",
                name="Employee One",
                user_id=users["employee"].id,
                department_id=dep.id,
                position_id=pos.id,
                shift_id=shift.id,
            ),
        )
        plan = catalog.create(db, actor, "plans", s.PlanCreate(name="Annual"))
        product = catalog.create(
            db, actor, "products", s.ProductCreate(name="Test kit", sku="KIT", price_cents=2500)
        )
        warehouse = catalog.create(db, actor, "warehouses", s.Named(name="Main"))
        stock = catalog.create(
            db, actor, "stock", s.StockCreate(product_id=product.id, warehouse_id=warehouse.id)
        )
        from erp.commerce.service import receive

        receive(db, actor, stock.id, 10, "initial")
        accounts = {}
        for code, kind in [("1000", "asset"), ("2100", "liability"), ("4000", "income")]:
            accounts[code] = catalog.create(
                db, actor, "accounts", s.AccountCreate(name="Account " + code, code=code, kind=kind)
            ).id
        return {
            "org": orgs[0],
            "org2": orgs[1],
            "actor": actor,
            "other": other,
            "users": users,
            "employee": employee,
            "department": dep,
            "position": pos,
            "shift": shift,
            "plan": plan,
            "product": product,
            "warehouse": warehouse,
            "stock": stock,
            "accounts": accounts,
        }


@pytest.fixture
def client():
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def headers(client, data):
    response = client.post("/api/v1/auth/login", json={"email": "admin@test.example", "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def url(data):
    return "/api/v1/orgs/" + data["org"].id
