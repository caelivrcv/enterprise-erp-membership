import re
import secrets

from erp.platform.models import OrganizationUser, User
from tests.conftest import PASSWORD
from tests.test_web import web_login


def test_organization_creation_requires_platform_access(client, data, headers, factory):
    payload = {"name": "New workspace", "timezone": "America/Guayaquil", "currency": "USD"}
    assert client.post("/api/v1/organizations", headers=headers, json=payload).status_code == 403
    with factory.begin() as db:
        db.get(User, data["users"]["admin"].id).platform_admin = True
    response = client.post("/api/v1/organizations", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    org_id = response.json()["id"]
    assert client.get("/api/v1/orgs/" + org_id + "/dashboard", headers=headers).status_code == 200
    assert (
        client.post(
            "/api/v1/organizations",
            headers=headers,
            json={**payload, "name": "Invalid zone", "timezone": "Mars/Olympus"},
        ).status_code
        == 422
    )


def test_user_role_assignment_and_existing_password_preserved(client, data, headers, url, factory):
    payload = {
        "name": "New hire",
        "email": "newhire@test.example",
        "password": secrets.token_urlsafe(24),
        "role": "employee",
    }
    created = client.post(url + "/users", headers=headers, json=payload)
    assert created.status_code == 201, created.text
    membership_id = created.json()["id"]
    assert (
        client.post(
            url + "/users/" + membership_id + "/role", headers=headers, json={"role": "hr_manager"}
        ).json()["role"]
        == "hr_manager"
    )
    with factory() as db:
        own_membership = (
            db.query(OrganizationUser)
            .filter_by(user_id=data["users"]["admin"].id, org_id=data["org"].id)
            .one()
        )
        existing_hash = db.get(User, data["users"]["other"].id).password_hash
    assert (
        client.post(
            url + "/users/" + own_membership.id + "/role", headers=headers, json={"role": "member"}
        ).status_code
        == 409
    )
    attach = client.post(url + "/users", headers=headers, json={**payload, "email": "other@test.example"})
    assert attach.status_code == 201
    with factory() as db:
        assert db.get(User, data["users"]["other"].id).password_hash == existing_hash
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": "other@test.example", "password": PASSWORD}
        ).status_code
        == 200
    )
    assert (
        client.post(
            url + "/users", headers=headers, json={**payload, "email": "OTHER@test.example"}
        ).status_code
        == 409
    )


def test_web_platform_organization_creation(client, data, factory):
    with factory.begin() as db:
        db.get(User, data["users"]["admin"].id).platform_admin = True
    csrf = web_login(client, data)
    assert client.get("/organizations/new").status_code == 200
    invalid = client.post(
        "/organizations/new",
        data={"csrf": csrf, "name": "Web new org", "timezone": "Invalid", "currency": "USD"},
    )
    assert invalid.status_code == 422 and "IANA timezone" in invalid.text
    response = client.post(
        "/organizations/new",
        data={"csrf": csrf, "name": "Web new org", "timezone": "UTC", "currency": "USD"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "Web new org" in client.get("/app").text


def test_web_user_creation_and_server_validation(client, data):
    csrf = web_login(client, data)
    payload = {
        "csrf": csrf,
        "name": "Web user",
        "email": "webuser@test.example",
        "password": "short",
        "role": "employee",
    }
    invalid = client.post("/app/users/new", data=payload)
    assert invalid.status_code == 422 and "password" in invalid.text
    payload["password"] = secrets.token_urlsafe(24)
    response = client.post("/app/users/new", data=payload, follow_redirects=False)
    assert response.status_code == 303
    action_path = response.headers["location"] + "/actions/role"
    form = client.get(action_path)
    key = re.search(r'name="command_key" value="([^"]+)"', form.text).group(1)
    assert (
        client.post(
            action_path, data={"csrf": csrf, "command_key": key, "role": "accountant"}, follow_redirects=False
        ).status_code
        == 303
    )
