from tests.conftest import register


def test_register_login_me_logout(client):
    account = register(client, "Auth Test Org")

    me = client.get("/api/auth/me", headers=account["headers"])
    assert me.status_code == 200
    assert me.json()["organization"]["name"] == "Auth Test Org"

    login = client.post("/api/auth/login", json={"email": account["email"], "password": account["password"]})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    # The logged-out token is revoked server-side.
    revoked = client.get("/api/auth/me", headers=headers)
    assert revoked.status_code == 401
    assert revoked.json()["error"]["code"] == "token_revoked"


def test_login_rejects_wrong_password(client):
    account = register(client, "Wrong Password Org")
    resp = client.post("/api/auth/login", json={"email": account["email"], "password": "not-the-password"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_credentials"


def test_login_unknown_email_gives_same_error(client):
    resp = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever123"})
    assert resp.status_code == 401
    assert resp.json()["error"]["message"] == "Invalid email or password."


def test_duplicate_email_rejected(client):
    account = register(client, "Dup Org")
    resp = client.post("/api/auth/register", json={
        "organization_name": "Other", "email": account["email"].upper(), "password": "Passw0rd!123"})
    assert resp.status_code == 409


def test_registration_validation(client):
    resp = client.post("/api/auth/register", json={
        "organization_name": "X", "email": "not-an-email", "password": "short"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_admin_endpoints_require_authentication(client):
    for method, path in [("get", "/api/documents"), ("get", "/api/assistant"), ("get", "/api/analytics/overview"),
                         ("post", "/api/assistant/regenerate-token"), ("delete", "/api/documents/some-id"),
                         ("get", "/api/organization")]:
        resp = getattr(client, method)(path)
        assert resp.status_code == 401, (method, path)


def test_tampered_jwt_rejected(client):
    account = register(client, "Tamper Org")
    token = account["headers"]["Authorization"].split()[1]
    bad = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401
