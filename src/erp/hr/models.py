from datetime import datetime, time

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from erp.core.db import Base
from erp.core.types import Identity, Timestamp


class Department(Identity, Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("org_id", "id"), UniqueConstraint("org_id", "name"))
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))


class Position(Identity, Base):
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("org_id", "id"), UniqueConstraint("org_id", "name"))
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))


class Shift(Identity, Base):
    __tablename__ = "shifts"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint("scheduled_minutes > 0 AND scheduled_minutes <= 1440"),
        CheckConstraint("break_minutes >= 0 AND break_minutes < scheduled_minutes"),
        CheckConstraint("grace_minutes >= 0 AND grace_minutes <= 120"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    starts_at: Mapped[time] = mapped_column(Time)
    scheduled_minutes: Mapped[int] = mapped_column(Integer, default=480)
    break_minutes: Mapped[int] = mapped_column(Integer, default=0)
    grace_minutes: Mapped[int] = mapped_column(Integer, default=5)


class Employee(Identity, Timestamp, Base):
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "code"),
        UniqueConstraint("org_id", "user_id"),
        ForeignKeyConstraint(["org_id", "department_id"], ["departments.org_id", "departments.id"]),
        ForeignKeyConstraint(["org_id", "position_id"], ["positions.org_id", "positions.id"]),
        ForeignKeyConstraint(["org_id", "shift_id"], ["shifts.org_id", "shifts.id"]),
        ForeignKeyConstraint(
            ["org_id", "user_id"], ["organization_users.org_id", "organization_users.user_id"]
        ),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(120))
    user_id: Mapped[str | None] = mapped_column(String(36))
    department_id: Mapped[str] = mapped_column(String(36))
    position_id: Mapped[str] = mapped_column(String(36))
    shift_id: Mapped[str] = mapped_column(String(36))


class Attendance(Identity, Timestamp, Base):
    __tablename__ = "attendance"
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "employee_id"], ["employees.org_id", "employees.id"]),
        CheckConstraint("clock_out IS NULL OR clock_out >= clock_in"),
        CheckConstraint("status IN ('open', 'pending', 'approved', 'rejected')"),
        Index(
            "uq_open_attendance",
            "org_id",
            "employee_id",
            unique=True,
            postgresql_where=text("clock_out IS NULL"),
        ),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    employee_id: Mapped[str] = mapped_column(String(36))
    clock_in: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    clock_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    scheduled_minutes: Mapped[int] = mapped_column(Integer)
    break_minutes: Mapped[int] = mapped_column(Integer)
    grace_minutes: Mapped[int] = mapped_column(Integer)
    worked_minutes: Mapped[int] = mapped_column(Integer, default=0)
    late_minutes: Mapped[int] = mapped_column(Integer, default=0)
    overtime_minutes: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="open")
    review_note: Mapped[str | None] = mapped_column(String(500))
    reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
