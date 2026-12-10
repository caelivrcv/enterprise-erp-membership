"""Resource metadata shared by read APIs and server-rendered administration.

Only explicit allowlists are used for resources, fields, filters and sort expressions.
Business commands remain in their domain services.
"""

from dataclasses import dataclass

from sqlalchemy import String, cast, func, or_, select

from erp import schemas as s
from erp.accounting.models import Account, Journal, JournalLine
from erp.accounting.service import post
from erp.commerce.models import Order, OrderLine, Payment, Product, Stock, StockMovement, Warehouse
from erp.commerce.service import create_order
from erp.core.errors import require
from erp.hr.models import Attendance, Department, Employee, Position, Shift
from erp.hr.service import create_employee
from erp.memberships.models import Member, MembershipHistory, Plan
from erp.memberships.service import register
from erp.platform.models import AuditEvent, OrganizationUser, User
from erp.platform.security import audit
from erp.platform.service import add_user


@dataclass(frozen=True)
class Resource:
    title: str
    model: type
    permission: str
    columns: tuple[str, ...]
    schema: type | None = None
    description: str = ""


RESOURCES = {
    "users": Resource(
        "Organization users",
        OrganizationUser,
        "platform",
        ("user_id", "role"),
        s.OrganizationUserCreate,
        "Assign organization access and roles. Existing users retain their credentials.",
    ),
    "departments": Resource("Departments", Department, "hr", ("name",), s.Named),
    "positions": Resource("Positions", Position, "hr", ("name",), s.Named),
    "shifts": Resource(
        "Work shifts",
        Shift,
        "attendance",
        ("name", "starts_at", "scheduled_minutes", "break_minutes", "grace_minutes"),
        s.ShiftCreate,
        "Shift times use the organization timezone. Breaks are deducted once per attendance session.",
    ),
    "employees": Resource(
        "Employees",
        Employee,
        "hr",
        ("code", "name", "department_id", "position_id", "shift_id"),
        s.EmployeeCreate,
    ),
    "attendance": Resource(
        "Attendance",
        Attendance,
        "attendance",
        (
            "employee_id",
            "clock_in",
            "clock_out",
            "worked_minutes",
            "late_minutes",
            "overtime_minutes",
            "status",
        ),
        description="Clock sessions, calculated minutes and supervisor decisions.",
    ),
    "plans": Resource(
        "Membership plans", Plan, "memberships", ("name", "term_days", "price_cents"), s.PlanCreate
    ),
    "members": Resource(
        "Members", Member, "memberships", ("name", "email", "plan_id", "status", "expires_at"), s.MemberCreate
    ),
    "products": Resource("Products", Product, "commerce", ("sku", "name", "price_cents"), s.ProductCreate),
    "warehouses": Resource("Warehouses", Warehouse, "commerce", ("name",), s.Named),
    "stock": Resource(
        "Warehouse stock",
        Stock,
        "commerce",
        ("product_id", "warehouse_id", "on_hand", "reserved", "available"),
        s.StockCreate,
        "Available stock equals on hand minus reserved. Open a stock record to receive goods.",
    ),
    "orders": Resource(
        "Sales orders",
        Order,
        "commerce",
        ("customer_name", "total_cents", "status", "created_at"),
        s.OrderCreate,
        "Create an order, reserve stock, simulate payment and confirm fulfillment.",
    ),
    "payments": Resource(
        "Simulated payments",
        Payment,
        "commerce",
        ("order_id", "amount_cents", "status", "created_at"),
        description="Development simulation only. Payments are initiated from a reserved sales order.",
    ),
    "accounts": Resource(
        "Chart of accounts", Account, "accounting", ("code", "name", "kind"), s.AccountCreate
    ),
    "journals": Resource(
        "Journal entries",
        Journal,
        "accounting",
        ("memo", "source", "reversal_of", "created_at"),
        s.JournalCreate,
        "Posted entries are immutable. Use a reversal to correct an entry.",
    ),
    "audit": Resource(
        "Audit history",
        AuditEvent,
        "audit",
        ("action", "entity_id", "actor_id", "created_at"),
        description="Operational history committed in the same transaction as each business command.",
    ),
}

SAFE_EXCLUDE = {"password_hash", "token_hash", "csrf", "card_token", "card_hash", "transaction_id"}


def serialize(entity):
    result = {
        column.name: getattr(entity, column.name)
        for column in entity.__table__.columns
        if column.name not in SAFE_EXCLUDE
    }
    if isinstance(entity, Stock):
        result["available"] = entity.available
    return result


def resource_for(actor, name):
    require(name in RESOURCES, "not_found", "Page not found.", 404)
    resource = RESOURCES[name]
    actor.check(resource.permission)
    return resource


def listing(db, actor, name, page=1, page_size=20, q="", sort="id", direction="asc", status=None):
    resource = resource_for(actor, name)
    model = resource.model
    require(1 <= page_size <= 100 and page >= 1, "pagination", "Invalid pagination.", 422)
    require(sort in (*resource.columns, "id"), "invalid_sort", "Choose a supported sort column.", 422)
    require(direction in {"asc", "desc"}, "invalid_sort", "Sort direction must be asc or desc.", 422)
    filters = [model.org_id == actor.org_id]
    if q:
        # Literal substring search, so '%' and '_' cannot become arbitrary wildcard expressions.
        filters.append(
            or_(*(cast(getattr(model, c), String).icontains(q, autoescape=True) for c in resource.columns))
        )
    if status:
        require(hasattr(model, "status"), "invalid_filter", "This resource has no status filter.", 422)
        filters.append(model.status == status)
    total = db.scalar(select(func.count()).select_from(model).where(*filters))
    column = getattr(model, sort)
    order = column.desc() if direction == "desc" else column.asc()
    items = db.scalars(
        select(model)
        .where(*filters)
        .order_by(order, model.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": [serialize(x) for x in items], "total": total, "page": page, "page_size": page_size}


def create(db, actor, name, data):
    resource = resource_for(actor, name)
    require(
        resource.schema is not None, "not_supported", "Use the workflow action to create this record.", 405
    )
    if name == "employees":
        return create_employee(db, actor, data)
    if name == "members":
        return register(db, actor, data)
    if name == "orders":
        return create_order(db, actor, data)
    if name == "journals":
        return post(db, actor, data.memo, [x.model_dump() for x in data.lines])
    if name == "users":
        return add_user(db, actor, data)
    if name == "shifts":
        require(
            data.break_minutes < data.scheduled_minutes,
            "invalid_break",
            "Break must be shorter than the shift.",
            422,
        )
    if name == "stock":
        from erp.platform.security import scoped

        scoped(db, Product, actor, data.product_id)
        scoped(db, Warehouse, actor, data.warehouse_id)
    entity = resource.model(org_id=actor.org_id, **data.model_dump())
    db.add(entity)
    db.flush()
    audit(db, actor, name + ".created", entity.id)
    return entity


def related(db, actor, name, entity_id):
    mapping = {
        "members": (MembershipHistory, "member_id"),
        "orders": (OrderLine, "order_id"),
        "journals": (JournalLine, "journal_id"),
        "stock": (StockMovement, "stock_id"),
    }
    if name not in mapping:
        return []
    model, field = mapping[name]
    ordering = (model.created_at, model.id) if hasattr(model, "created_at") else (model.id,)
    return [
        serialize(x)
        for x in db.scalars(
            select(model)
            .where(model.org_id == actor.org_id, getattr(model, field) == entity_id)
            .order_by(*ordering)
        ).all()
    ]


def labels_for(db, actor):
    labels = {}
    groups = (
        (Department, "hr"),
        (Position, "hr"),
        (Shift, "attendance"),
        (Employee, "attendance"),
        (Plan, "memberships"),
        (Product, "commerce"),
        (Warehouse, "commerce"),
        (Account, "accounting"),
    )
    for model, permission in groups:
        if actor.allows(permission) or (model == Shift and actor.allows("hr")):
            labels.update(
                {x.id: x.name for x in db.scalars(select(model).where(model.org_id == actor.org_id)).all()}
            )
    if actor.allows("platform") or actor.allows("audit"):
        users = db.scalars(
            select(User)
            .join(OrganizationUser, OrganizationUser.user_id == User.id)
            .where(OrganizationUser.org_id == actor.org_id)
        ).all()
        labels.update({x.id: x.name for x in users})
    return labels
