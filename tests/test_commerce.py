from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select

from erp import schemas as s
from erp.accounting.models import Account, Journal
from erp.commerce.models import CommandResult, Order, Payment, Stock, StockMovement
from erp.commerce.service import confirm, create_order, pay, reserve
from erp.core.errors import DomainError
from erp.platform.models import AuditEvent


def make_order(factory, data, quantity=2):
    with factory.begin() as db:
        return create_order(
            db,
            data["actor"],
            s.OrderCreate(
                customer_name="Test customer",
                warehouse_id=data["warehouse"].id,
                lines=[s.OrderItem(product_id=data["product"].id, quantity=quantity)],
            ),
        )


def test_sales_workflow_api(client, headers, data, url):
    response = client.post(
        url + "/orders",
        headers=headers,
        json={
            "customer_name": "Test customer",
            "warehouse_id": data["warehouse"].id,
            "lines": [{"product_id": data["product"].id, "quantity": 2}],
        },
    )
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["total_cents"] == 5000
    path = url + "/orders/" + order["id"]
    assert client.post(path + "/confirm", headers=headers).status_code == 409
    reserve_headers = {**headers, "Idempotency-Key": "reservation-1"}
    assert client.post(path + "/reserve", headers=reserve_headers).json()["status"] == "reserved"
    assert client.post(path + "/reserve", headers=reserve_headers).status_code == 200
    assert client.get(url + "/stock/" + data["stock"].id, headers=headers).json()["reserved"] == 2
    payment_headers = {**headers, "Idempotency-Key": "payment-1"}
    wrong = client.post(path + "/payments", headers=payment_headers, json={"amount_cents": 1})
    assert wrong.status_code == 422
    payment = client.post(path + "/payments", headers=payment_headers, json={"amount_cents": 5000}).json()
    repeat = client.post(path + "/payments", headers=payment_headers, json={"amount_cents": 5000}).json()
    assert repeat["id"] == payment["id"]
    assert (
        client.post(
            path + "/payments", headers=payment_headers, json={"amount_cents": 5000, "outcome": "declined"}
        ).status_code
        == 409
    )
    assert client.post(path + "/cancel", headers=headers).status_code == 409
    assert client.post(path + "/confirm", headers=headers).json()["status"] == "confirmed"
    stock = client.get(url + "/stock/" + data["stock"].id, headers=headers).json()
    assert (stock["on_hand"], stock["reserved"]) == (8, 0)
    entries = client.get(url + "/journals", headers=headers).json()
    assert entries["total"] == 2
    balances = {x["code"]: x for x in client.get(url + "/ledger", headers=headers).json()["items"]}
    assert balances["1000"]["balance_cents"] == 5000
    assert balances["2100"]["balance_cents"] == 0
    assert balances["4000"]["balance_cents"] == -5000
    assert client.post(path + "/confirm", headers=headers).status_code == 409


def test_concurrent_stock_reservations_never_oversell(factory, data):
    orders = [make_order(factory, data, 7) for _ in range(2)]
    barrier = Barrier(2)

    def worker(index):
        barrier.wait(timeout=10)
        try:
            with factory.begin() as db:
                reserve(db, data["actor"], orders[index].id, "concurrent-" + str(index))
            return "reserved"
        except DomainError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, range(2)))
    assert sorted(results) == ["insufficient_stock", "reserved"]
    with factory() as db:
        stock = db.get(Stock, data["stock"].id)
        assert stock.on_hand == 10 and stock.reserved == 7
        assert db.scalar(select(func.count()).select_from(Order).where(Order.status == "reserved")) == 1


def test_concurrent_idempotent_payment(factory, data):
    order = make_order(factory, data)
    with factory.begin() as db:
        reserve(db, data["actor"], order.id, "reserve")
    barrier = Barrier(2)

    def worker(_):
        barrier.wait(timeout=10)
        with factory.begin() as db:
            return pay(db, data["actor"], order.id, 5000, "succeeded", "same-key").id

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(worker, range(2)))
    assert ids[0] == ids[1]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Payment)) == 1
        assert db.scalar(select(func.count()).select_from(Journal)) == 1


def test_idempotent_receipts_and_declined_payment(client, headers, data, url, factory):
    key = {**headers, "Idempotency-Key": "receipt"}
    path = url + "/stock/" + data["stock"].id + "/receive"
    assert client.post(path, headers=key, json={"quantity": 5}).status_code == 200
    assert client.post(path, headers=key, json={"quantity": 5}).json()["on_hand"] == 15
    assert client.post(path, headers=key, json={"quantity": 6}).status_code == 409
    assert client.post(path, headers=headers, json={"quantity": 5}).status_code == 422
    order = make_order(factory, data)
    with factory.begin() as db:
        reserve(db, data["actor"], order.id, "reserve")
        payment = pay(db, data["actor"], order.id, 5000, "declined", "decline")
        assert payment.status == "declined"
    with factory() as db:
        assert db.get(Order, order.id).status == "reserved"
        assert db.scalar(select(func.count()).select_from(Journal)) == 0
    assert (
        client.post(url + "/orders/" + order.id + "/cancel", headers=headers).json()["status"] == "cancelled"
    )
    with factory() as db:
        assert db.get(Stock, data["stock"].id).reserved == 0


def test_confirmation_rolls_back_inventory_order_and_audit_when_posting_fails(factory, data):
    order = make_order(factory, data)
    with factory.begin() as db:
        reserve(db, data["actor"], order.id, "reserve")
        pay(db, data["actor"], order.id, 5000, "succeeded", "pay")
        db.delete(db.get(Account, data["accounts"]["4000"]))
    with factory() as db:
        before = db.scalar(select(func.count()).select_from(AuditEvent))
        movements = db.scalar(select(func.count()).select_from(StockMovement))
    with pytest.raises(DomainError, match="revenue account"):
        with factory.begin() as db:
            confirm(db, data["actor"], order.id)
    with factory() as db:
        stock = db.get(Stock, data["stock"].id)
        assert (stock.on_hand, stock.reserved) == (10, 2)
        assert db.get(Order, order.id).status == "paid"
        assert db.scalar(select(func.count()).select_from(Journal)) == 1
        assert db.scalar(select(func.count()).select_from(AuditEvent)) == before
        assert db.scalar(select(func.count()).select_from(StockMovement)) == movements


def test_failed_payment_rolls_back_payment_and_idempotency_key(factory, data):
    order = make_order(factory, data)
    with factory.begin() as db:
        reserve(db, data["actor"], order.id, "reserve")
        db.delete(db.get(Account, data["accounts"]["1000"]))
    with pytest.raises(DomainError):
        with factory.begin() as db:
            pay(db, data["actor"], order.id, 5000, "succeeded", "pay")
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Payment)) == 0
        assert (
            db.scalar(select(func.count()).select_from(CommandResult).where(CommandResult.scope == "pay"))
            == 0
        )
        assert db.get(Order, order.id).status == "reserved"
