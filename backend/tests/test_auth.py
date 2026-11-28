import jwt

from app.config import get_settings


def test_first_user_is_admin_next_are_members(register):
    first, _ = register("first@example.com")
    second, _ = register("second@example.com")
    assert first["role"] == "admin"
    assert second["role"] == "member"


def test_register_duplicate_email_case_insensitive(client, register):
    register("dup@example.com")
    response = client.post(
        "/api/auth/register",
        json={"email": "DUP@example.com", "display_name": "x", "password": "parola-sigura-1"},
    )
    assert response.status_code == 409


def test_register_validates_input(client):
    response = client.post(
        "/api/auth/register", json={"email": "not-an-email", "display_name": "x", "password": "short"}
    )
    assert response.status_code == 422


def test_password_is_not_stored_in_clear(db_session, register):
    from app.models import User

    register("hash@example.com", password="parola-sigura-1")
    user = db_session.query(User).one()
    assert user.password_hash != "parola-sigura-1"
    assert user.password_hash.startswith("$2")


def test_login_and_me(client, register):
    register("login@example.com", "Login")
    response = client.post(
        "/api/auth/login", json={"email": "login@example.com", "password": "parola-sigura-1"}
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "login@example.com"


def test_login_wrong_password(client, register):
    register("wrong@example.com")
    response = client.post("/api/auth/login", json={"email": "wrong@example.com", "password": "nope"})
    assert response.status_code == 401


def test_login_rate_limited_after_failures(client, register):
    register("brute@example.com")
    for _ in range(get_settings().login_max_attempts):
        client.post("/api/auth/login", json={"email": "brute@example.com", "password": "nope"})
    # Even the right password is refused while blocked
    response = client.post(
        "/api/auth/login", json={"email": "brute@example.com", "password": "parola-sigura-1"}
    )
    assert response.status_code == 429


def test_me_requires_token(client):
    assert client.get("/api/me").status_code == 401


def test_rejects_forged_and_expired_tokens(client, register):
    user, _ = register("forge@example.com")
    forged = jwt.encode({"sub": str(user["id"]), "iss": "taskflow", "exp": 9999999999}, "wrong-key-wrong-key-wrong-key-123", algorithm="HS256")
    assert client.get("/api/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401

    settings = get_settings()
    expired = jwt.encode({"sub": str(user["id"]), "iss": "taskflow", "exp": 1}, settings.jwt_secret, algorithm="HS256")
    assert client.get("/api/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_users_list_and_role_change_admin_only(client, admin, member):
    _, admin_headers = admin
    member_user, member_headers = member

    assert client.get("/api/users", headers=member_headers).status_code == 403
    users = client.get("/api/users?search=ana", headers=admin_headers).json()
    assert [u["email"] for u in users] == ["ana@example.com"]

    response = client.patch(f"/api/users/{member_user['id']}", json={"role": "admin"}, headers=admin_headers)
    assert response.json()["role"] == "admin"
    # Role is read from the DB, so the member's existing token now has admin rights
    assert client.get("/api/users", headers=member_headers).status_code == 200


def test_admin_cannot_demote_self(client, admin):
    admin_user, headers = admin
    response = client.patch(f"/api/users/{admin_user['id']}", json={"role": "member"}, headers=headers)
    assert response.status_code == 400
