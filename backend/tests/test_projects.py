def create_project(client, headers, name="Cloud"):
    response = client.post("/api/projects", json={"name": name, "description": "d"}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_only_admin_creates_projects(client, admin, member):
    _, member_headers = member
    assert client.post("/api/projects", json={"name": "x"}, headers=member_headers).status_code == 403
    project = create_project(client, admin[1])
    assert project["name"] == "Cloud"


def test_member_sees_only_own_projects(client, admin, member):
    _, admin_headers = admin
    member_user, member_headers = member
    mine = create_project(client, admin_headers, "Mine")
    other = create_project(client, admin_headers, "Other")
    client.post(f"/api/projects/{mine['id']}/members/{member_user['id']}", headers=admin_headers)

    names = [p["name"] for p in client.get("/api/projects", headers=member_headers).json()]
    assert names == ["Mine"]
    assert client.get(f"/api/projects/{other['id']}", headers=member_headers).status_code == 404
    assert len(client.get("/api/projects", headers=admin_headers).json()) == 2


def test_member_cannot_modify_project(client, admin, member):
    member_user, member_headers = member
    project = create_project(client, admin[1])
    client.post(f"/api/projects/{project['id']}/members/{member_user['id']}", headers=admin[1])
    assert client.patch(f"/api/projects/{project['id']}", json={"name": "x"}, headers=member_headers).status_code == 403
    assert client.delete(f"/api/projects/{project['id']}", headers=member_headers).status_code == 403


def test_update_and_delete_project(client, admin):
    _, headers = admin
    project = create_project(client, headers)
    updated = client.patch(f"/api/projects/{project['id']}", json={"name": "Nou"}, headers=headers).json()
    assert updated["name"] == "Nou"
    assert updated["description"] == "d"
    assert client.delete(f"/api/projects/{project['id']}", headers=headers).status_code == 204
    assert client.get(f"/api/projects/{project['id']}", headers=headers).status_code == 404


def test_members_add_list_remove(client, admin, member):
    _, admin_headers = admin
    member_user, member_headers = member
    project = create_project(client, admin_headers)
    url = f"/api/projects/{project['id']}/members"

    assert client.post(f"{url}/{member_user['id']}", headers=admin_headers).status_code == 201
    assert client.post(f"{url}/{member_user['id']}", headers=admin_headers).status_code == 409
    emails = [u["email"] for u in client.get(url, headers=member_headers).json()]
    assert emails == ["admin@example.com", "ana@example.com"]

    assert client.delete(f"{url}/{member_user['id']}", headers=admin_headers).status_code == 204
    assert client.get(url, headers=member_headers).status_code == 404
