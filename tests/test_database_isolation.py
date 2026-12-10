from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from erp import catalog
from erp import schemas as s
from erp.accounting.service import post
from erp.commerce.service import create_order
from erp.hr.models import Employee
from erp.hr.service import clock_in, clock_out
from tests.conftest import PASSWORD


def test_cross_tenant_detail_and_mutation_isolation_all_slices(client, data, factory):
    with factory.begin() as db:
        member = catalog.create(
            db,
            data["actor"],
            "members",
            s.MemberCreate(name="First org member", email="first@test.example", plan_id=data["plan"].id),
        )
        order = create_order(
            db,
            data["actor"],
            s.OrderCreate(
                customer_name="First org",
                warehouse_id=data["warehouse"].id,
                lines=[s.OrderItem(product_id=data["product"].id, quantity=1)],
            ),
        )
        journal = post(
            db,
            data["actor"],
            "First org journal",
            [
                {"account_id": data["accounts"]["1000"], "debit_cents": 100, "credit_cents": 0},
                {"account_id": data["accounts"]["4000"], "debit_cents": 0, "credit_cents": 100},
            ],
        )
        at = datetime(2026, 1, 1, 14, tzinfo=UTC)
        attendance = clock_in(db, data["actor"], data["employee"].id, at)
        clock_out(db, data["actor"], attendance.id, at + timedelta(hours=8))
    token = client.post(
        "/api/v1/auth/login", json={"email": "other@test.example", "password": PASSWORD}
    ).json()["access_token"]
    headers = {"Authorization": "Bearer " + token, "Idempotency-Key": "other-key"}
    base = "/api/v1/orgs/" + data["org2"].id
    for name, entity_id in [
        ("employees", data["employee"].id),
        ("attendance", attendance.id),
        ("members", member.id),
        ("orders", order.id),
        ("journals", journal.id),
        ("stock", data["stock"].id),
    ]:
        assert client.get(base + "/" + name + "/" + entity_id, headers=headers).status_code == 404
        assert client.get(base + "/" + name, headers=headers).json()["total"] == 0
    commands = [
        ("attendance/" + attendance.id + "/review", {"decision": "approved", "note": "Intrusion"}),
        ("members/" + member.id + "/transition", {"target": "approved"}),
        ("orders/" + order.id + "/reserve", {}),
        ("orders/" + order.id + "/payments", {"amount_cents": 2500}),
        ("journals/" + journal.id + "/reverse", {}),
        ("stock/" + data["stock"].id + "/receive", {"quantity": 1}),
    ]
    for path, body in commands:
        assert client.post(base + "/" + path, headers=headers, json=body).status_code == 404
    assert client.get(base + "/members/" + member.id + "/card", headers=headers).status_code == 404


def test_database_composite_foreign_key_rejects_cross_tenant_employee(factory, data):
    with pytest.raises(IntegrityError):
        with factory.begin() as db:
            db.add(
                Employee(
                    org_id=data["org2"].id,
                    name="Invalid cross tenant",
                    code="BAD",
                    department_id=data["department"].id,
                    position_id=data["position"].id,
                    shift_id=data["shift"].id,
                )
            )


def test_append_only_audit_history_is_protected(factory, data):
    with pytest.raises(IntegrityError):
        with factory.begin() as db:
            db.execute(
                text("UPDATE audit_events SET action = 'tampered' WHERE org_id = :org"),
                {"org": data["org"].id},
            )


def test_malformed_multi_line_forms_return_validation(client, data):
    from tests.test_web import web_login

    csrf = web_login(client, data)
    response = client.post(
        "/app/orders/new",
        data={
            "csrf": csrf,
            "customer_name": "Malformed",
            "warehouse_id": data["warehouse"].id,
            "line_product_id": data["product"].id,
        },
    )
    assert response.status_code == 422
