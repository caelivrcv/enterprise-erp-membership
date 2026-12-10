"""Explicit model registry used by migrations; no schema creation at application startup."""

from erp.accounting.models import Account, Journal, JournalLine
from erp.commerce.models import (
    CommandResult,
    Order,
    OrderLine,
    Payment,
    Product,
    Stock,
    StockMovement,
    Warehouse,
)
from erp.hr.models import Attendance, Department, Employee, Position, Shift
from erp.memberships.models import Member, MembershipHistory, Plan
from erp.platform.models import AuditEvent, LoginSession, Organization, OrganizationUser, User

__all__ = [
    "Account",
    "Journal",
    "JournalLine",
    "CommandResult",
    "Order",
    "OrderLine",
    "Payment",
    "Product",
    "Stock",
    "StockMovement",
    "Warehouse",
    "Attendance",
    "Department",
    "Employee",
    "Position",
    "Shift",
    "Member",
    "MembershipHistory",
    "Plan",
    "AuditEvent",
    "LoginSession",
    "Organization",
    "OrganizationUser",
    "User",
]
