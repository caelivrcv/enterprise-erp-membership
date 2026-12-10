from sqlalchemy import func, select

from erp.core.errors import require
from erp.platform.models import Organization, OrganizationUser, User
from erp.platform.security import ROLES, Actor, audit, hasher


def create_organization(db, user, data):
    require(user.platform_admin, "forbidden", "Platform administrator access is required.", 403)
    organization = Organization(**data.model_dump())
    db.add(organization)
    db.flush()
    db.add(OrganizationUser(org_id=organization.id, user_id=user.id, role="organization_admin"))
    audit(db, Actor(user.id, organization.id, "organization_admin"), "organization.created", organization.id)
    return organization


def add_user(db, actor, data):
    actor.check("platform")
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user is None:
        user = User(name=data.name, email=data.email.lower(), password_hash=hasher.hash(data.password))
        db.add(user)
        db.flush()
    else:
        require(
            not db.scalar(
                select(OrganizationUser.id).where(
                    OrganizationUser.org_id == actor.org_id, OrganizationUser.user_id == user.id
                )
            ),
            "duplicate_membership",
            "This user already belongs to the organization.",
        )
        # Existing account credentials are never overwritten by an organization administrator.
    membership = OrganizationUser(org_id=actor.org_id, user_id=user.id, role=data.role)
    db.add(membership)
    db.flush()
    audit(db, actor, "organization_user.added", membership.id, role=data.role)
    return membership


def change_role(db, actor, membership_id, role):
    from erp.platform.security import scoped

    actor.check("platform")
    membership = scoped(db, OrganizationUser, actor, membership_id, lock=True)
    require(
        membership.user_id != actor.user_id,
        "self_role_change",
        "Ask another administrator to change your role.",
    )
    require(role in ROLES, "invalid_role", "Unknown role.", 422)
    membership.role = role
    audit(db, actor, "organization_user.role_changed", membership.id, role=role)
    return membership


def organizations_for(db, user_id):
    return db.scalars(
        select(Organization)
        .join(OrganizationUser, OrganizationUser.org_id == Organization.id)
        .where(OrganizationUser.user_id == user_id)
        .order_by(Organization.name)
    ).all()


def dashboard(db, actor):
    from erp.accounting.models import Journal
    from erp.commerce.models import Order, Product, Stock
    from erp.hr.models import Attendance, Employee
    from erp.memberships.models import Member

    metrics = []
    for permission, model, label in (
        ("hr", Employee, "Employees"),
        ("attendance", Attendance, "Attendance sessions"),
        ("memberships", Member, "Registered members"),
        ("commerce", Order, "Sales orders"),
        ("accounting", Journal, "Posted journal entries"),
    ):
        if actor.allows(permission):
            count = db.scalar(select(func.count()).select_from(model).where(model.org_id == actor.org_id))
            metrics.append({"label": label, "value": count})
    attention = []
    if actor.allows("attendance"):
        count = db.scalar(
            select(func.count())
            .select_from(Attendance)
            .where(Attendance.org_id == actor.org_id, Attendance.status == "pending")
        )
        attention.append(
            {"label": "Attendance awaiting review", "count": count, "url": "/app/attendance?status=pending"}
        )
    if actor.allows("memberships"):
        count = db.scalar(
            select(func.count())
            .select_from(Member)
            .where(Member.org_id == actor.org_id, Member.status == "pending")
        )
        attention.append(
            {"label": "Membership applications", "count": count, "url": "/app/members?status=pending"}
        )
    if actor.allows("commerce"):
        count = db.scalar(
            select(func.count())
            .select_from(Order)
            .where(Order.org_id == actor.org_id, Order.status == "paid")
        )
        attention.append(
            {"label": "Paid orders ready to confirm", "count": count, "url": "/app/orders?status=paid"}
        )
        low = (
            db.execute(
                select(Product.name, Stock.on_hand, Stock.reserved, Stock.available.label("available"))
                .join(Stock, (Stock.product_id == Product.id) & (Stock.org_id == Product.org_id))
                .where(Product.org_id == actor.org_id, Stock.available <= 5)
                .limit(10)
            )
            .mappings()
            .all()
        )
    else:
        low = []
    return {"metrics": metrics, "attention": attention, "low_stock": [dict(x) for x in low]}
