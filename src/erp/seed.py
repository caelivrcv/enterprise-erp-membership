"""Explicit development-only fictitious demo data. Never runs during application startup."""

import argparse
import os
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import select

from erp import catalog
from erp import schemas as s
from erp.commerce import service as commerce
from erp.core.config import get_settings
from erp.core.db import SessionLocal
from erp.core.errors import require
from erp.core.types import now
from erp.hr import service as hr
from erp.memberships import service as memberships
from erp.platform.models import Organization, OrganizationUser, User
from erp.platform.security import Actor, hasher

PERSONAS = [
    ("platform", "Morgan Ellis", "organization_admin"),
    ("admin", "Alex Rivera", "organization_admin"),
    ("hr", "Jordan Chen", "hr_manager"),
    ("supervisor", "Sam Torres", "attendance_supervisor"),
    ("accountant", "Taylor Brooks", "accountant"),
    ("warehouse", "Casey Reed", "warehouse_manager"),
    ("membership", "Jamie Park", "membership_manager"),
    ("employee", "Riley Vega", "employee"),
    ("member", "Avery Sol", "member"),
]


def demo_password():
    value = os.environ.get("ERP_DEMO_PASSWORD", "")
    require(
        12 <= len(value) <= 200 and value == value.strip(),
        "demo_password_required",
        "Set ERP_DEMO_PASSWORD to 12–200 characters without surrounding whitespace.",
        422,
    )
    return value


def reset_demo_passwords(db):
    require(
        get_settings().environment == "development",
        "seed_disabled",
        "Demo password changes are allowed only in development.",
    )
    password = demo_password()
    emails = [f"{handle}@demo.example" for handle, _, _ in PERSONAS]
    users = db.scalars(select(User).where(User.email.in_(emails))).all()
    require(
        len(users) == len(emails),
        "demo_missing",
        "Initialize the complete demo before rotating its passwords.",
    )
    from sqlalchemy import delete

    from erp.platform.models import LoginSession

    for user in users:
        user.password_hash = hasher.hash(password)
    db.execute(delete(LoginSession).where(LoginSession.user_id.in_([user.id for user in users])))
    print(f"Updated {len(users)} demo accounts and revoked their sessions; the password was not printed.")


def seed_demo(db):
    require(
        get_settings().environment == "development",
        "seed_disabled",
        "Demo seeding is allowed only in development.",
    )
    if db.scalar(select(Organization.id).where(Organization.name == "Harbor Cooperative")):
        print("Demo organization already exists; no records changed.")
        return
    password = demo_password()
    first = Organization(name="Harbor Cooperative", timezone="America/Guayaquil", currency="USD")
    second = Organization(name="Sierra Community", timezone="America/Guayaquil", currency="USD")
    db.add_all([first, second])
    db.flush()
    users = {}
    for handle, name, role in PERSONAS:
        user = User(
            email=f"{handle}@demo.example",
            name=name,
            password_hash=hasher.hash(password),
            platform_admin=handle == "platform",
        )
        db.add(user)
        db.flush()
        db.add(OrganizationUser(org_id=first.id, user_id=user.id, role=role))
        users[handle] = user
    db.add(OrganizationUser(org_id=second.id, user_id=users["platform"].id, role="organization_admin"))
    db.flush()
    for org in (first, second):
        actor = Actor(users["platform"].id, org.id, "organization_admin")
        department = catalog.create(db, actor, "departments", s.Named(name="Operations"))
        position = catalog.create(db, actor, "positions", s.Named(name="Operations specialist"))
        shift = catalog.create(
            db,
            actor,
            "shifts",
            s.ShiftCreate(name="Day shift", starts_at=time(9), scheduled_minutes=540, break_minutes=60),
        )
        for code, name, kind in [
            ("1000", "Simulated cash", "asset"),
            ("2100", "Customer deposits", "liability"),
            ("3000", "Opening equity", "equity"),
            ("4000", "Sales revenue", "income"),
            ("5000", "Operating expenses", "expense"),
        ]:
            catalog.create(db, actor, "accounts", s.AccountCreate(code=code, name=name, kind=kind))
        employee = catalog.create(
            db,
            actor,
            "employees",
            s.EmployeeCreate(
                name="Riley Vega" if org == first else "Drew Lane",
                code="EMP-001",
                department_id=department.id,
                position_id=position.id,
                shift_id=shift.id,
                user_id=users["employee"].id if org == first else None,
            ),
        )
        day = now().date() - timedelta(days=1)
        checkin = datetime.combine(day, time(14, 12), UTC)
        record = hr.clock_in(db, actor, employee.id, checkin)
        hr.clock_out(db, actor, record.id, checkin + timedelta(hours=9, minutes=10))
        approved = hr.clock_in(db, actor, employee.id, checkin - timedelta(days=1))
        hr.clock_out(db, actor, approved.id, checkin - timedelta(days=1) + timedelta(hours=9))
        hr.review(db, actor, approved.id, "approved", "Reviewed against the day shift.")
        plan = catalog.create(
            db, actor, "plans", s.PlanCreate(name="Community annual", term_days=365, price_cents=6000)
        )
        active = catalog.create(
            db,
            actor,
            "members",
            s.MemberCreate(
                name="Avery Sol" if org == first else "Quinn Lake",
                email="avery@fiction.example" if org == first else "quinn@fiction.example",
                plan_id=plan.id,
                user_id=users["member"].id if org == first else None,
            ),
        )
        memberships.transition(db, actor, active.id, "approved")
        memberships.transition(db, actor, active.id, "active")
        catalog.create(
            db,
            actor,
            "members",
            s.MemberCreate(name="Robin Hayes", email="robin@fiction.example", plan_id=plan.id),
        )
        warehouse = catalog.create(db, actor, "warehouses", s.Named(name="Main warehouse"))
        products = []
        for sku, name, price, qty in [
            ("KIT-001", "Welcome kit", 2500, 40),
            ("BAG-002", "Cooperative tote", 1800, 20),
            ("BOT-003", "Steel water bottle", 3200, 4),
        ]:
            product = catalog.create(
                db, actor, "products", s.ProductCreate(sku=sku, name=name, price_cents=price)
            )
            stock = catalog.create(
                db, actor, "stock", s.StockCreate(warehouse_id=warehouse.id, product_id=product.id)
            )
            commerce.receive(db, actor, stock.id, qty, "demo-receive-" + sku)
            products.append(product)
        for stage, customer in [
            ("confirmed", "Avery Sol"),
            ("paid", "Robin Hayes"),
            ("reserved", "Riley Vega"),
            ("draft", "Parker West"),
        ]:
            order = commerce.create_order(
                db,
                actor,
                s.OrderCreate(
                    customer_name=customer,
                    warehouse_id=warehouse.id,
                    lines=[s.OrderItem(product_id=products[0].id, quantity=2)],
                ),
            )
            if stage in {"reserved", "paid", "confirmed"}:
                commerce.reserve(db, actor, order.id, "demo-reserve-" + stage)
            if stage in {"paid", "confirmed"}:
                commerce.pay(db, actor, order.id, order.total_cents, "succeeded", "demo-pay-" + stage)
            if stage == "confirmed":
                commerce.confirm(db, actor, order.id)
    print("Created two fictitious organizations and nine demo accounts using the locally supplied password.")


def main():
    parser = argparse.ArgumentParser(
        description="Initialize fictitious development data; never use for production."
    )
    parser.add_argument(
        "--demo", action="store_true", required=True, help="Acknowledge demo-only accounts and credentials"
    )
    parser.add_argument(
        "--reset-demo-passwords",
        action="store_true",
        help="Explicitly rotate only existing demo account passwords and revoke their sessions",
    )
    args = parser.parse_args()
    require(
        get_settings().environment == "development",
        "seed_disabled",
        "Set ERP_ENVIRONMENT=development to seed demo data.",
    )
    with SessionLocal.begin() as db:
        if args.reset_demo_passwords:
            reset_demo_passwords(db)
        else:
            seed_demo(db)


if __name__ == "__main__":
    main()
