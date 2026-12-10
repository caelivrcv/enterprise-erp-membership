import hashlib
import json

from sqlalchemy import select, text

from erp.accounting.models import Account
from erp.accounting.service import post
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
from erp.core.errors import require
from erp.platform.security import audit, scoped


def idempotent(db, actor, scope, key, payload, model, operation):
    require(
        bool(key) and len(key) <= 100,
        "idempotency_key",
        "Provide an Idempotency-Key of 1–100 characters.",
        422,
    )
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": f"{actor.org_id}:{scope}:{key}"},
    )
    previous = db.scalar(
        select(CommandResult).where(
            CommandResult.org_id == actor.org_id, CommandResult.scope == scope, CommandResult.key == key
        )
    )
    if previous:
        require(
            previous.fingerprint == fingerprint,
            "idempotency_conflict",
            "This key was already used with different input.",
        )
        return scoped(db, model, actor, previous.result_id)
    result = operation()
    db.flush()
    db.add(
        CommandResult(org_id=actor.org_id, scope=scope, key=key, fingerprint=fingerprint, result_id=result.id)
    )
    db.flush()
    return result


def create_order(db, actor, data):
    actor.check("commerce")
    scoped(db, Warehouse, actor, data.warehouse_id)
    require(
        len({x.product_id for x in data.lines}) == len(data.lines),
        "duplicate_product",
        "Combine duplicate product lines.",
        422,
    )
    priced = [(line, scoped(db, Product, actor, line.product_id).price_cents) for line in data.lines]
    total = sum(line.quantity * price for line, price in priced)
    require(total <= 2_000_000_000, "amount_limit", "Order exceeds the supported amount.", 422)
    order = Order(
        org_id=actor.org_id,
        warehouse_id=data.warehouse_id,
        customer_name=data.customer_name,
        total_cents=total,
    )
    db.add(order)
    db.flush()
    for line, price in priced:
        db.add(
            OrderLine(
                org_id=actor.org_id,
                order_id=order.id,
                product_id=line.product_id,
                quantity=line.quantity,
                unit_price_cents=price,
            )
        )
    audit(db, actor, "order.created", order.id)
    db.flush()
    return order


def stock_lines(db, actor, order):
    lines = db.scalars(
        select(OrderLine)
        .where(OrderLine.org_id == actor.org_id, OrderLine.order_id == order.id)
        .order_by(OrderLine.product_id)
    ).all()
    # Global product ordering prevents multi-line reservations taking locks in opposite order.
    result = []
    for line in lines:
        stock = db.scalar(
            select(Stock)
            .where(
                Stock.org_id == actor.org_id,
                Stock.warehouse_id == order.warehouse_id,
                Stock.product_id == line.product_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        require(stock is not None, "stock_missing", "This product is not stocked in the selected warehouse.")
        result.append((line, stock))
    return result


def movement(db, actor, stock, quantity, reserved, reason):
    db.add(
        StockMovement(
            org_id=actor.org_id,
            stock_id=stock.id,
            quantity_delta=quantity,
            reserved_delta=reserved,
            reason=reason,
        )
    )


def reserve(db, actor, order_id, key):
    actor.check("commerce")

    def operation():
        order = scoped(db, Order, actor, order_id, lock=True)
        require(order.status == "draft", "invalid_transition", "Only draft orders can reserve stock.")
        pairs = stock_lines(db, actor, order)
        for line, stock in pairs:
            require(
                stock.available >= line.quantity,
                "insufficient_stock",
                "There is not enough available stock.",
            )
        for line, stock in pairs:
            stock.reserved += line.quantity
            movement(db, actor, stock, 0, line.quantity, "order.reserved:" + order.id)
        order.status = "reserved"
        audit(db, actor, "order.reserved", order.id)
        return order

    return idempotent(db, actor, "reserve", key, {"order_id": order_id}, Order, operation)


def receive(db, actor, stock_id, quantity, key):
    actor.check("commerce")
    require(
        0 < quantity <= 1_000_000,
        "invalid_quantity",
        "Receipt quantity must be between 1 and 1,000,000.",
        422,
    )

    def operation():
        stock = scoped(db, Stock, actor, stock_id, lock=True)
        require(
            stock.on_hand + quantity <= 2_000_000_000,
            "quantity_limit",
            "Stock quantity exceeds the limit.",
            422,
        )
        stock.on_hand += quantity
        movement(db, actor, stock, quantity, 0, "goods.received")
        audit(db, actor, "stock.received", stock.id, quantity=quantity)
        return stock

    return idempotent(
        db, actor, "receive", key, {"stock_id": stock_id, "quantity": quantity}, Stock, operation
    )


def pay(db, actor, order_id, amount_cents, outcome, key):
    actor.check("commerce")
    require(outcome in {"succeeded", "declined"}, "invalid_outcome", "Choose succeeded or declined.", 422)

    def operation():
        order = scoped(db, Order, actor, order_id, lock=True)
        require(order.status == "reserved", "invalid_transition", "Payment requires a reserved order.")
        require(
            amount_cents == order.total_cents, "amount_mismatch", "Payment must equal the order total.", 422
        )
        payment = Payment(org_id=actor.org_id, order_id=order.id, amount_cents=amount_cents, status=outcome)
        db.add(payment)
        db.flush()
        if outcome == "succeeded":
            accounts = {
                x.code: x.id for x in db.scalars(select(Account).where(Account.org_id == actor.org_id))
            }
            require(
                "1000" in accounts and "2100" in accounts,
                "posting_configuration",
                "Create accounts 1000 (cash) and 2100 (customer deposits) before payment.",
            )
            post(
                db,
                actor,
                "Simulated customer payment",
                [
                    {"account_id": accounts["1000"], "debit_cents": amount_cents, "credit_cents": 0},
                    {"account_id": accounts["2100"], "debit_cents": 0, "credit_cents": amount_cents},
                ],
                source="payment:" + payment.id,
                internal=True,
            )
            order.status = "paid"
        audit(db, actor, "payment." + outcome, payment.id, order_id=order.id)
        return payment

    return idempotent(
        db,
        actor,
        "pay",
        key,
        {"order_id": order_id, "amount_cents": amount_cents, "outcome": outcome},
        Payment,
        operation,
    )


def confirm(db, actor, order_id):
    actor.check("commerce")
    order = scoped(db, Order, actor, order_id, lock=True)
    require(order.status == "paid", "invalid_transition", "Only paid orders can be confirmed.")
    for line, stock in stock_lines(db, actor, order):
        require(
            stock.reserved >= line.quantity,
            "reservation_missing",
            "The order's stock reservation is missing.",
        )
        stock.reserved -= line.quantity
        stock.on_hand -= line.quantity
        movement(db, actor, stock, -line.quantity, -line.quantity, "order.confirmed:" + order.id)
    accounts = {x.code: x.id for x in db.scalars(select(Account).where(Account.org_id == actor.org_id))}
    require(
        "2100" in accounts and "4000" in accounts,
        "posting_configuration",
        "Create deposit account 2100 and revenue account 4000 before confirmation.",
    )
    post(
        db,
        actor,
        "Sales order confirmation",
        [
            {"account_id": accounts["2100"], "debit_cents": order.total_cents, "credit_cents": 0},
            {"account_id": accounts["4000"], "debit_cents": 0, "credit_cents": order.total_cents},
        ],
        source="order:" + order.id,
        internal=True,
    )
    order.status = "confirmed"
    audit(db, actor, "order.confirmed", order.id)
    return order


def cancel(db, actor, order_id):
    actor.check("commerce")
    order = scoped(db, Order, actor, order_id, lock=True)
    require(
        order.status in {"draft", "reserved"}, "invalid_transition", "Only unpaid orders can be cancelled."
    )
    if order.status == "reserved":
        for line, stock in stock_lines(db, actor, order):
            stock.reserved -= line.quantity
            movement(db, actor, stock, 0, -line.quantity, "order.cancelled:" + order.id)
    order.status = "cancelled"
    audit(db, actor, "order.cancelled", order.id)
    return order
