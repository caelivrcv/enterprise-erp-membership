from datetime import time
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

Name = Annotated[str, Field(min_length=1, max_length=100)]
Identifier = Annotated[str, Field(min_length=36, max_length=36)]
Money = Annotated[int, Field(ge=1, le=100_000_000)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("email", check_fields=False)
    @classmethod
    def normalize_email(cls, value):
        return value.lower()

    @field_validator("*", mode="before")
    @classmethod
    def empty_optional(cls, value, info):
        if value == "" and info.field_name.endswith("user_id"):
            return None
        return value


class Named(Schema):
    name: Name


class OrganizationCreate(Named):
    timezone: str = "America/Guayaquil"
    currency: Literal["USD"] = "USD"

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Use an IANA timezone such as America/Guayaquil") from None
        return value


class Login(Schema):
    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Annotated[str, Field(min_length=1, max_length=200)]


class OrganizationUserCreate(Schema):
    name: Name
    email: Annotated[str, Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)]
    password: Annotated[str, Field(min_length=12, max_length=200)]
    role: Literal[
        "organization_admin",
        "hr_manager",
        "attendance_supervisor",
        "accountant",
        "warehouse_manager",
        "membership_manager",
        "employee",
        "member",
    ]


class RoleUpdate(Schema):
    role: Literal[
        "organization_admin",
        "hr_manager",
        "attendance_supervisor",
        "accountant",
        "warehouse_manager",
        "membership_manager",
        "employee",
        "member",
    ]


class ShiftCreate(Named):
    starts_at: time
    scheduled_minutes: Annotated[int, Field(ge=1, le=1440)] = 480
    break_minutes: Annotated[int, Field(ge=0, le=240)] = 0
    grace_minutes: Annotated[int, Field(ge=0, le=120)] = 5


class EmployeeCreate(Schema):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    code: Annotated[str, Field(min_length=1, max_length=30)]
    department_id: Identifier
    position_id: Identifier
    shift_id: Identifier
    user_id: Identifier | None = None


class ClockIn(Schema):
    employee_id: Identifier
    at: AwareDatetime | None = None


class ClockOut(Schema):
    at: AwareDatetime | None = None


class Review(Schema):
    decision: Literal["approved", "rejected"]
    note: Annotated[str, Field(min_length=1, max_length=500)]


class PlanCreate(Named):
    term_days: Annotated[int, Field(ge=1, le=3660)] = 365
    price_cents: Annotated[int, Field(ge=0, le=100_000_000)] = 0


class MemberCreate(Schema):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    email: Annotated[str, Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)]
    plan_id: Identifier
    user_id: Identifier | None = None


class MemberTransition(Schema):
    target: Literal["approved", "active", "suspended"]


class ProductCreate(Named):
    sku: Annotated[str, Field(min_length=1, max_length=40)]
    price_cents: Money


class StockCreate(Schema):
    warehouse_id: Identifier
    product_id: Identifier


class Receipt(Schema):
    quantity: Annotated[int, Field(ge=1, le=1_000_000)]


class OrderItem(Schema):
    product_id: Identifier
    quantity: Annotated[int, Field(ge=1, le=100_000)]


class OrderCreate(Schema):
    customer_name: Annotated[str, Field(min_length=1, max_length=120)]
    warehouse_id: Identifier
    lines: Annotated[list[OrderItem], Field(min_length=1, max_length=50)]


class PaymentCreate(Schema):
    amount_cents: Annotated[int, Field(ge=1, le=2_000_000_000)]
    outcome: Literal["succeeded", "declined"] = "succeeded"


class AccountCreate(Named):
    code: Annotated[str, Field(min_length=1, max_length=20)]
    kind: Literal["asset", "liability", "equity", "income", "expense"]


class JournalItem(Schema):
    account_id: Identifier
    debit_cents: Annotated[int, Field(ge=0, le=100_000_000)] = 0
    credit_cents: Annotated[int, Field(ge=0, le=100_000_000)] = 0


class JournalCreate(Schema):
    memo: Annotated[str, Field(min_length=1, max_length=200)]
    lines: Annotated[list[JournalItem], Field(min_length=2, max_length=100)]


class OrgSelection(Schema):
    org_id: UUID
