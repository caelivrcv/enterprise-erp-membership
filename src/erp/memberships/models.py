from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from erp.core.db import Base
from erp.core.types import Identity, Timestamp


class Plan(Identity, Timestamp, Base):
    __tablename__ = "membership_plans"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "name"),
        CheckConstraint("term_days > 0 AND price_cents >= 0"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    term_days: Mapped[int] = mapped_column(Integer, default=365)
    price_cents: Mapped[int] = mapped_column(Integer, default=0)


class Member(Identity, Timestamp, Base):
    __tablename__ = "members"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "email"),
        UniqueConstraint("org_id", "user_id"),
        ForeignKeyConstraint(["org_id", "plan_id"], ["membership_plans.org_id", "membership_plans.id"]),
        ForeignKeyConstraint(
            ["org_id", "user_id"], ["organization_users.org_id", "organization_users.user_id"]
        ),
        CheckConstraint("status IN ('pending', 'approved', 'active', 'suspended')"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    plan_id: Mapped[str] = mapped_column(String(36))
    user_id: Mapped[str | None] = mapped_column(String(36))
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    card_token: Mapped[str | None] = mapped_column(String(64))
    card_hash: Mapped[str | None] = mapped_column(String(64), unique=True)


class MembershipHistory(Identity, Timestamp, Base):
    __tablename__ = "membership_history"
    __table_args__ = (ForeignKeyConstraint(["org_id", "member_id"], ["members.org_id", "members.id"]),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    member_id: Mapped[str] = mapped_column(String(36))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
