from tests.conftest import ask, register, upload, SAMPLE_DIR


def test_assistant_created_at_registration_with_embed_code(client, org):
    assistant = client.get("/api/assistant", headers=org["headers"]).json()
    token = assistant["token"]
    assert token.startswith("ast_") and len(token) > 40
    assert assistant["assistant_url"].endswith(f"/assistant/{token}")
    assert f'src="{assistant["assistant_url"]}"' in assistant["embed_code"]
    assert "<iframe" in assistant["embed_code"]
    assert f'data-assistant-token="{token}"' in assistant["script_embed_code"]

    embed = client.get("/api/assistant/embed-code", headers=org["headers"]).json()
    assert embed["iframe"] == assistant["embed_code"]


def test_token_reveals_nothing_about_the_organization(client):
    account = register(client, "Secretive Org")
    token = client.get("/api/assistant", headers=account["headers"]).json()["token"]
    assert account["organization_id"] not in token
    assert "secretive" not in token.lower()
    assert account["email"].split("@")[0] not in token


def test_public_info_endpoint(client, org):
    token = client.get("/api/assistant", headers=org["headers"]).json()["token"]
    info = client.get(f"/api/public/assistant/{token}")
    assert info.status_code == 200
    assert set(info.json()) == {"name", "organization_name", "welcome_message"}
    assert client.get("/api/public/assistant/ast_nope").status_code == 404


def test_regenerating_token_invalidates_the_old_one(client):
    account = register(client, "Regen Org")
    upload(client, account["headers"], "Leave_Policy.pdf",
           (SAMPLE_DIR / "organization_b" / "Leave_Policy.pdf").read_bytes())
    old = client.get("/api/assistant", headers=account["headers"]).json()["token"]
    assert ask(client, old, "How do I apply for leave?").status_code == 200

    new = client.post("/api/assistant/regenerate-token", headers=account["headers"]).json()["token"]
    assert new != old
    resp = ask(client, old, "How do I apply for leave?")
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "invalid_assistant_token"
    assert ask(client, new, "How do I apply for leave?").json()["status"] == "answered"


def test_deactivated_assistant_rejects_questions(client, org):
    token = client.get("/api/assistant", headers=org["headers"]).json()["token"]
    client.patch("/api/assistant", headers=org["headers"], json={"is_active": False})
    assert ask(client, token, "hello?").status_code == 404
    client.patch("/api/assistant", headers=org["headers"], json={"is_active": True})
    assert ask(client, token, "hello?").status_code == 200


def test_update_organization_and_assistant(client, org):
    assert client.patch("/api/organization", headers=org["headers"], json={"name": "Renamed Org"}).json()["name"] \
        == "Renamed Org"
    updated = client.patch("/api/assistant", headers=org["headers"],
                           json={"name": "Helpdesk", "welcome_message": "Ask me!"}).json()
    assert updated["name"] == "Helpdesk" and updated["welcome_message"] == "Ask me!"


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
