from datetime import UTC, datetime

from erp.memberships.models import Member


def register(client, headers, url, data):
    response = client.post(
        url + "/members",
        headers=headers,
        json={
            "name": "Test Member",
            "email": "new@test.example",
            "plan_id": data["plan"].id,
            "user_id": data["users"]["member"].id,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_activation_qr_card_verification_and_revocation(client, headers, data, url):
    member_id = register(client, headers, url, data)
    path = url + "/members/" + member_id
    assert client.post(path + "/transition", json={"target": "active"}, headers=headers).status_code == 409
    assert client.get(path + "/card", headers=headers).status_code == 409
    for target in ["approved", "active"]:
        assert client.post(path + "/transition", json={"target": target}, headers=headers).status_code == 200
    card = client.get(path + "/card", headers=headers).json()
    token = card["verification_url"].rsplit("/", 1)[1]
    assert client.get(card["qr_url"], headers=headers).headers["content-type"].startswith("image/svg+xml")
    public = client.get("/api/v1/cards/" + token + "/verify").json()
    assert public["valid"] and "name" not in public and "email" not in public
    assert "card_token" not in client.get(path, headers=headers).text
    assert client.post(path + "/transition", json={"target": "suspended"}, headers=headers).status_code == 200
    assert not client.get("/api/v1/cards/" + token + "/verify").json()["valid"]
    assert client.post(path + "/transition", json={"target": "active"}, headers=headers).status_code == 200
    assert not client.get("/api/v1/cards/" + token + "/verify").json()["valid"]
    assert len(client.get(path, headers=headers).json()["related"]) == 5


def test_expired_unknown_and_cross_tenant_card(client, headers, data, url, factory):
    member_id = register(client, headers, url, data)
    path = url + "/members/" + member_id
    for target in ["approved", "active"]:
        client.post(path + "/transition", headers=headers, json={"target": target})
    token = client.get(path + "/card", headers=headers).json()["verification_url"].rsplit("/", 1)[1]
    with factory.begin() as db:
        db.get(Member, member_id).expires_at = datetime(2020, 1, 1, tzinfo=UTC)
    assert not client.get("/api/v1/cards/" + token + "/verify").json()["valid"]
    assert not client.get("/api/v1/cards/unknown/verify").json()["valid"]
    assert client.get(path + "/card", headers=headers).status_code == 409
