from sqlalchemy import select

from erp.platform.models import LoginSession, User
from erp.platform.security import digest
from tests.conftest import PASSWORD


def test_authentication_logout_and_password_hash(client, data, factory):
    bad = client.post("/api/v1/auth/login", json={"email": "admin@test.example", "password": "wrong"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"
    assert client.get("/api/v1/auth/me").status_code == 401
    response = client.post("/api/v1/auth/login", json={"email": "admin@test.example", "password": PASSWORD})
    token = response.json()["access_token"]
    auth = {"Authorization": "Bearer " + token}
    assert client.get("/api/v1/auth/me", headers=auth).json()["email"] == "admin@test.example"
    with factory() as db:
        assert db.get(User, data["users"]["admin"].id).password_hash.startswith("$argon2id$")
        assert db.get(LoginSession, digest(token)) is not None
    assert client.post("/api/v1/auth/logout", headers=auth).status_code == 204
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 401


def test_tenant_isolation_and_scoped_foreign_keys(client, headers, data, url):
    forbidden = client.get("/api/v1/orgs/" + data["org2"].id + "/products", headers=headers)
    assert forbidden.status_code == 403
    other_login = client.post(
        "/api/v1/auth/login", json={"email": "other@test.example", "password": PASSWORD}
    )
    other_headers = {"Authorization": "Bearer " + other_login.json()["access_token"]}
    other_url = "/api/v1/orgs/" + data["org2"].id
    assert client.get(other_url + "/products/" + data["product"].id, headers=other_headers).status_code == 404
    assert client.get(other_url + "/products", headers=other_headers).json()["total"] == 0
    bad = client.post(
        other_url + "/stock",
        headers=other_headers,
        json={"warehouse_id": data["warehouse"].id, "product_id": data["product"].id},
    )
    assert bad.status_code == 404
    assert client.get(url + "/products", headers=headers).json()["total"] == 1


def test_employee_cannot_administer_or_clock_another_employee(client, data, url):
    token = client.post(
        "/api/v1/auth/login", json={"email": "employee@test.example", "password": PASSWORD}
    ).json()["access_token"]
    auth = {"Authorization": "Bearer " + token}
    assert client.get(url + "/products", headers=auth).status_code == 403
    assert client.post(url + "/departments", json={"name": "Unauthorized"}, headers=auth).status_code == 403
    assert client.get(url + "/self", headers=auth).json()["employee"]["id"] == data["employee"].id
    # Self-service cannot supply a historical clock timestamp.
    assert (
        client.post(
            url + "/attendance/clock-in",
            json={"employee_id": data["employee"].id, "at": "2026-01-01T12:00:00Z"},
            headers=auth,
        ).status_code
        == 403
    )


def test_platform_administrator_has_no_implicit_tenant_bypass(client, data, headers, factory):
    with factory.begin() as db:
        db.get(User, data["users"]["admin"].id).platform_admin = True
    response = client.get("/api/v1/orgs/" + data["org2"].id + "/dashboard", headers=headers)
    assert response.status_code == 403


def test_inactive_and_expired_sessions(client, headers, data, factory):
    from datetime import UTC, datetime

    with factory.begin() as db:
        db.scalar(
            select(LoginSession).where(LoginSession.user_id == data["users"]["admin"].id)
        ).expires_at = datetime(2000, 1, 1, tzinfo=UTC)
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    with factory.begin() as db:
        db.get(User, data["users"]["admin"].id).active = False
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": "admin@test.example", "password": PASSWORD}
        ).status_code
        == 401
    )


def test_validation_pagination_sort_search_and_secrets(client, headers, data, url):
    assert client.get(url + "/products?page_size=101", headers=headers).status_code == 422
    assert client.get(url + "/products?sort=password_hash", headers=headers).status_code == 422
    assert client.get(url + "/products?q=Test", headers=headers).json()["total"] == 1
    assert client.get(url + "/products?q=%25", headers=headers).json()["total"] == 0
    assert client.get(url + "/products?page=2&page_size=1", headers=headers).json()["items"] == []
    assert (
        client.post(
            url + "/products", headers=headers, json={"name": "", "sku": "BAD", "price_cents": -1}
        ).status_code
        == 422
    )
    text = client.get(url + "/users", headers=headers).text
    assert "password_hash" not in text and "$argon2" not in text
    assert (
        client.post(
            url + "/products",
            headers=headers,
            json={"name": "No extra", "sku": "EX", "price_cents": 1, "org_id": data["org2"].id},
        ).status_code
        == 422
    )
