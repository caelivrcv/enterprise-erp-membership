from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Integer, String, UniqueConstraint
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column

from erp.core.db import Base
from erp.core.types import Identity, Timestamp


class Product(Identity, Timestamp, Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "sku"),
        CheckConstraint("price_cents > 0"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    sku: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    price_cents: Mapped[int] = mapped_column(Integer)


class Warehouse(Identity, Base):
    __tablename__ = "warehouses"
    __table_args__ = (UniqueConstraint("org_id", "id"), UniqueConstraint("org_id", "name"))
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))


class Stock(Identity, Base):
    __tablename__ = "stock"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "warehouse_id", "product_id"),
        ForeignKeyConstraint(["org_id", "warehouse_id"], ["warehouses.org_id", "warehouses.id"]),
        ForeignKeyConstraint(["org_id", "product_id"], ["products.org_id", "products.id"]),
        CheckConstraint("on_hand >= 0 AND reserved >= 0 AND reserved <= on_hand"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(36))
    product_id: Mapped[str] = mapped_column(String(36))
    on_hand: Mapped[int] = mapped_column(Integer, default=0)
    reserved: Mapped[int] = mapped_column(Integer, default=0)

    @hybrid_property
    def available(self):
        return self.on_hand - self.reserved


class Order(Identity, Timestamp, Base):
    __tablename__ = "sales_orders"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        ForeignKeyConstraint(["org_id", "warehouse_id"], ["warehouses.org_id", "warehouses.id"]),
        CheckConstraint("total_cents > 0"),
        CheckConstraint("status IN ('draft', 'reserved', 'paid', 'confirmed', 'cancelled')"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(36))
    customer_name: Mapped[str] = mapped_column(String(120))
    total_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="draft")


class OrderLine(Identity, Base):
    __tablename__ = "order_lines"
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "order_id"], ["sales_orders.org_id", "sales_orders.id"]),
        ForeignKeyConstraint(["org_id", "product_id"], ["products.org_id", "products.id"]),
        UniqueConstraint("org_id", "order_id", "product_id"),
        CheckConstraint("quantity > 0 AND unit_price_cents > 0"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    order_id: Mapped[str] = mapped_column(String(36), index=True)
    product_id: Mapped[str] = mapped_column(String(36))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_cents: Mapped[int] = mapped_column(Integer)


class Payment(Identity, Timestamp, Base):
    __tablename__ = "payments"
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "order_id"], ["sales_orders.org_id", "sales_orders.id"]),
        CheckConstraint("amount_cents > 0"),
        CheckConstraint("status IN ('succeeded', 'declined')"),
    )
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    order_id: Mapped[str] = mapped_column(String(36), index=True)
    amount_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))
    method: Mapped[str] = mapped_column(String(30), default="simulation")


class StockMovement(Identity, Timestamp, Base):
    __tablename__ = "stock_movements"
    __table_args__ = (ForeignKeyConstraint(["org_id", "stock_id"], ["stock.org_id", "stock.id"]),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    stock_id: Mapped[str] = mapped_column(String(36))
    quantity_delta: Mapped[int] = mapped_column(Integer)
    reserved_delta: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(100))


class CommandResult(Identity, Timestamp, Base):
    __tablename__ = "command_results"
    __table_args__ = (UniqueConstraint("org_id", "scope", "key"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    scope: Mapped[str] = mapped_column(String(40))
    key: Mapped[str] = mapped_column(String(100))
    fingerprint: Mapped[str] = mapped_column(String(64))
    result_id: Mapped[str] = mapped_column(String(36))
