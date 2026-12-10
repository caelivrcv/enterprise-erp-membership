import re

import pytest

from tests.conftest import PASSWORD


def web_login(client, data, handle="admin"):
    response = client.get("/login")
    csrf = re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)
    response = client.post(
        "/login",
        data={"email": handle + "@test.example", "password": PASSWORD, "csrf": csrf},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    response = client.get("/organizations")
    csrf = re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)
    response = client.post(
        "/organizations/select", data={"org_id": data["org"].id, "csrf": csrf}, follow_redirects=False
    )
    assert response.status_code == 303, response.text
    return csrf


def form_key(client, path):
    response = client.get(path)
    assert response.status_code == 200, response.text
    match = re.search(r'name="command_key" value="([^"]+)"', response.text)
    return match.group(1) if match else ""


def test_every_administrative_page_and_create_form_renders(client, data):
    from erp.catalog import RESOURCES

    web_login(client, data)
    for path in ["/app", "/self", "/app/ledger", "/app/attendance/clock-in", "/docs"]:
        response = client.get(path)
        assert response.status_code == 200, (path, response.text)
    for name, resource in RESOURCES.items():
        response = client.get("/app/" + name)
        assert response.status_code == 200, (name, response.text)
        if resource.schema:
            response = client.get("/app/" + name + "/new")
            assert response.status_code == 200, (name, response.text)


def test_web_csrf_login_logout_and_role_navigation(client, data, url):
    assert (
        client.post("/login", data={"email": "admin@test.example", "password": PASSWORD}).status_code == 403
    )
    csrf = web_login(client, data, "employee")
    response = client.get("/self")
    assert "My attendance" in response.text
    assert 'href="/app/accounts"' not in response.text
    assert client.get("/app/accounts").status_code == 403
    assert client.post("/self/clock-in", data={}).status_code == 403
    # Cookie-authenticated API requests require CSRF too.
    assert (
        client.post(url + "/attendance/clock-in", json={"employee_id": data["employee"].id}).status_code
        == 403
    )
    assert client.post("/self/clock-in", data={"csrf": csrf}, follow_redirects=False).status_code == 303
    own = client.get(url + "/self").json()
    record_id = own["attendance"][0]["id"]
    assert (
        client.post("/self/clock-out/" + record_id, data={"csrf": csrf}, follow_redirects=False).status_code
        == 303
    )
    assert client.post("/logout", data={"csrf": csrf}, follow_redirects=False).status_code == 303
    assert client.get("/self", follow_redirects=False).headers["location"] == "/login"


def test_web_member_registration_activation_and_card(client, data):
    csrf = web_login(client, data)
    response = client.post(
        "/app/members/new",
        data={
            "csrf": csrf,
            "name": "Web member",
            "email": "web@test.example",
            "plan_id": data["plan"].id,
            "user_id": "",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    path = response.headers["location"]
    for action in ["approve", "activate"]:
        action_path = path + "/actions/" + action
        key = form_key(client, action_path)
        response = client.post(action_path, data={"csrf": csrf, "command_key": key}, follow_redirects=False)
        assert response.status_code == 303, response.text
    response = client.get("/cards/" + path.rsplit("/", 1)[1])
    assert response.status_code == 200 and 'alt="QR code' in response.text
    assert "Status history" in client.get(path).text


def test_web_sales_end_to_end(client, data):
    csrf = web_login(client, data)
    # Encoding uses repeated form field names for multi-line orders.
    response = client.post(
        "/app/orders/new",
        data={
            "csrf": csrf,
            "customer_name": "Web customer",
            "warehouse_id": data["warehouse"].id,
            "line_product_id": data["product"].id,
            "line_quantity": "2",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    path = response.headers["location"]
    for action in ["reserve", "pay", "confirm"]:
        action_path = path + "/actions/" + action
        payload = {"csrf": csrf, "command_key": form_key(client, action_path)}
        if action == "pay":
            payload.update(amount_cents="5000", outcome="succeeded")
        response = client.post(action_path, data=payload, follow_redirects=False)
        assert response.status_code == 303, response.text
    response = client.get(path)
    assert "Confirmed" in response.text
    assert "Sales order confirmation" in client.get("/app/journals").text
    assert "$50.00" in client.get("/app/ledger").text


def test_web_journal_post_reversal_and_error_display(client, data):
    csrf = web_login(client, data)
    payload = {
        "csrf": csrf,
        "memo": "Web journal",
        "line_account_id": [data["accounts"]["1000"], data["accounts"]["4000"]],
        "line_debit_cents": ["1000", "0"],
        "line_credit_cents": ["0", "900"],
    }
    response = client.post("/app/journals/new", data=payload)
    assert response.status_code == 422 and "Total debits must equal total credits" in response.text
    assert 'value="Web journal"' in response.text
    payload["line_credit_cents"] = ["0", "1000"]
    response = client.post("/app/journals/new", data=payload, follow_redirects=False)
    assert response.status_code == 303, response.text
    path = response.headers["location"]
    action_path = path + "/actions/reverse"
    response = client.post(
        action_path, data={"csrf": csrf, "command_key": form_key(client, action_path)}, follow_redirects=False
    )
    assert response.status_code == 303, response.text
    assert "Reversal: Web journal" in client.get("/app/journals").text


def test_web_attendance_review(client, data):
    csrf = web_login(client, data)
    response = client.post(
        "/app/attendance/clock-in",
        data={"csrf": csrf, "employee_id": data["employee"].id},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    path = response.headers["location"]
    for action, fields in [
        ("clock-out", {}),
        ("review", {"decision": "approved", "note": "Reviewed via web"}),
    ]:
        action_path = path + "/actions/" + action
        response = client.post(
            action_path,
            data={"csrf": csrf, "command_key": form_key(client, action_path), **fields},
            follow_redirects=False,
        )
        assert response.status_code == 303, response.text
    assert "Reviewed via web" in client.get(path).text


@pytest.mark.parametrize(
    "path",
    [
        "/static/app.css",
        "/static/app.js",
        "/static/vendor/bootstrap.min.css",
        "/static/vendor/swagger-ui-bundle.js",
        "/openapi.json",
    ],
)
def test_offline_assets_and_documentation(client, path):
    response = client.get(path)
    assert response.status_code == 200
