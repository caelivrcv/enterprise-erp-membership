from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from erp.core.db import Base
from erp.core.types import Identity, Timestamp


class Account(Identity, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "code"),
        CheckConstraint("kind IN ('asset', 'liability', 'equity', 'income', 'expense')"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(20))


class Journal(Identity, Timestamp, Base):
    __tablename__ = "journals"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "source"),
        UniqueConstraint("org_id", "reversal_of"),
        ForeignKeyConstraint(["org_id", "reversal_of"], ["journals.org_id", "journals.id"]),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    memo: Mapped[str] = mapped_column(String(200))
    source: Mapped[str | None] = mapped_column(String(100))
    reversal_of: Mapped[str | None] = mapped_column(String(36))
    posted_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    transaction_id: Mapped[int] = mapped_column(BigInteger, server_default=text("txid_current()"))


class JournalLine(Identity, Base):
    __tablename__ = "journal_lines"
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "journal_id"], ["journals.org_id", "journals.id"]),
        ForeignKeyConstraint(["org_id", "account_id"], ["accounts.org_id", "accounts.id"]),
        CheckConstraint(
            "debit_cents >= 0 AND credit_cents >= 0 AND ((debit_cents > 0 AND credit_cents = 0) OR (credit_cents > 0 AND debit_cents = 0))"
        ),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    journal_id: Mapped[str] = mapped_column(String(36), index=True)
    account_id: Mapped[str] = mapped_column(String(36))
    debit_cents: Mapped[int] = mapped_column(Integer, default=0)
    credit_cents: Mapped[int] = mapped_column(Integer, default=0)
