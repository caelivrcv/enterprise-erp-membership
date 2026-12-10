"""Transport-neutral workflow dispatch shared by administrative forms."""

from erp import schemas as s
from erp.accounting import service as accounting
from erp.commerce import service as commerce
from erp.core.errors import DomainError
from erp.hr import service as hr
from erp.memberships import service as memberships
from erp.platform import service as platform


def actions(name, entity, actor):
    status = getattr(entity, "status", None)
    if name == "attendance":
        return (
            [("clock-out", "Clock out")]
            if status == "open"
            else [("review", "Review attendance")]
            if status == "pending"
            else []
        )
    if name == "members":
        return {
            "pending": [("approve", "Approve application")],
            "approved": [("activate", "Activate membership")],
            "active": [("suspend", "Suspend membership")],
            "suspended": [("activate", "Reactivate membership")],
        }.get(status, [])
    if name == "orders":
        return {
            "draft": [("reserve", "Reserve stock"), ("cancel", "Cancel order")],
            "reserved": [("pay", "Simulate payment"), ("cancel", "Cancel order")],
            "paid": [("confirm", "Confirm order")],
        }.get(status, [])
    if name == "stock":
        return [("receive", "Receive goods")]
    if name == "journals" and not entity.reversal_of:
        return [("reverse", "Reverse entry")]
    if name == "users" and entity.user_id != actor.user_id:
        return [("role", "Change role")]
    return []


ACTION_SCHEMAS = {
    "clock-in": s.ClockIn,
    "clock-out": s.ClockOut,
    "review": s.Review,
    "receive": s.Receipt,
    "pay": s.PaymentCreate,
    "role": s.RoleUpdate,
}


def execute(db, actor, name, entity_id, action, data, key):
    if name == "attendance" and action == "clock-out":
        return hr.clock_out(db, actor, entity_id, data.at)
    if name == "attendance" and action == "review":
        return hr.review(db, actor, entity_id, data.decision, data.note)
    if name == "members" and action in {"approve", "activate", "suspend"}:
        return memberships.transition(
            db,
            actor,
            entity_id,
            {"approve": "approved", "activate": "active", "suspend": "suspended"}[action],
        )
    if name == "orders":
        if action == "reserve":
            return commerce.reserve(db, actor, entity_id, key)
        if action == "pay":
            return commerce.pay(db, actor, entity_id, data.amount_cents, data.outcome, key)
        if action == "confirm":
            return commerce.confirm(db, actor, entity_id)
        if action == "cancel":
            return commerce.cancel(db, actor, entity_id)
    if name == "stock" and action == "receive":
        return commerce.receive(db, actor, entity_id, data.quantity, key)
    if name == "journals" and action == "reverse":
        return accounting.reverse(db, actor, entity_id)
    if name == "users" and action == "role":
        return platform.change_role(db, actor, entity_id, data.role)
    raise DomainError("not_found", "Action not found.", 404)
