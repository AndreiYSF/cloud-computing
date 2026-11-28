import pytest


@pytest.fixture
def project(client, admin, member):
    """Project with the admin and Ana as members."""
    _, admin_headers = admin
    member_user, _ = member
    project = client.post("/api/projects", json={"name": "Cloud"}, headers=admin_headers).json()
    client.post(f"/api/projects/{project['id']}/members/{member_user['id']}", headers=admin_headers)
    return project


def create_task(client, headers, project_id, **fields):
    body = {"title": "Task", **fields}
    response = client.post(f"/api/projects/{project_id}/tasks", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_admin_creates_task_with_assignee_and_deadline(client, admin, member, project):
    member_user, _ = member
    task = create_task(
        client, admin[1], project["id"],
        title="Private Endpoint", priority="high",
        deadline="2027-01-10T14:00:00+02:00", assignee_id=member_user["id"],
    )
    assert task["status"] == "todo"
    assert task["assignee"]["email"] == "ana@example.com"
    assert task["deadline"] == "2027-01-10T12:00:00Z"


def test_member_cannot_create_task(client, member, project):
    response = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "x"}, headers=member[1])
    assert response.status_code == 403


def test_assignee_must_be_project_member(client, admin, other_member, project):
    outsider, _ = other_member
    response = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "x", "assignee_id": outsider["id"]},
        headers=admin[1],
    )
    assert response.status_code == 400


def test_filters(client, admin, member, project):
    member_user, member_headers = member
    url = f"/api/projects/{project['id']}/tasks"
    create_task(client, admin[1], project["id"], title="A", priority="high", assignee_id=member_user["id"])
    create_task(client, admin[1], project["id"], title="B", priority="low")

    titles = lambda r: sorted(t["title"] for t in r.json())  # noqa: E731
    assert titles(client.get(url, headers=member_headers)) == ["A", "B"]
    assert titles(client.get(f"{url}?priority=high", headers=member_headers)) == ["A"]
    assert titles(client.get(f"{url}?assignee=me", headers=member_headers)) == ["A"]
    assert titles(client.get(f"{url}?status=done", headers=member_headers)) == []
    assert client.get(f"{url}?status=bogus", headers=member_headers).status_code == 422


def test_assignee_changes_only_status(client, admin, member, project):
    member_user, member_headers = member
    task = create_task(client, admin[1], project["id"], assignee_id=member_user["id"])
    url = f"/api/tasks/{task['id']}"

    response = client.patch(url, json={"status": "in_progress"}, headers=member_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"
    assert client.patch(url, json={"title": "hack"}, headers=member_headers).status_code == 403


def test_non_assignee_member_cannot_change_task(client, admin, project, register):
    other, other_headers = register("ion@example.com")
    client.post(f"/api/projects/{project['id']}/members/{other['id']}", headers=admin[1])
    task = create_task(client, admin[1], project["id"])
    assert client.patch(f"/api/tasks/{task['id']}", json={"status": "done"}, headers=other_headers).status_code == 403


def test_outsider_cannot_see_tasks(client, admin, other_member, project):
    _, outsider_headers = other_member
    task = create_task(client, admin[1], project["id"])
    assert client.get(f"/api/tasks/{task['id']}", headers=outsider_headers).status_code == 404
    assert client.get(f"/api/projects/{project['id']}/tasks", headers=outsider_headers).status_code == 404


def test_admin_updates_and_deletes_task(client, admin, project):
    task = create_task(client, admin[1], project["id"], deadline="2027-01-10T12:00:00Z")
    url = f"/api/tasks/{task['id']}"
    updated = client.patch(url, json={"title": "Nou", "deadline": None}, headers=admin[1]).json()
    assert updated["title"] == "Nou"
    assert updated["deadline"] is None
    assert client.patch(url, json={"status": None}, headers=admin[1]).status_code == 422
    assert client.delete(url, headers=admin[1]).status_code == 204
    assert client.get(url, headers=admin[1]).status_code == 404


def test_removing_member_unassigns_tasks(client, admin, member, project):
    member_user, _ = member
    task = create_task(client, admin[1], project["id"], assignee_id=member_user["id"])
    client.delete(f"/api/projects/{project['id']}/members/{member_user['id']}", headers=admin[1])
    assert client.get(f"/api/tasks/{task['id']}", headers=admin[1]).json()["assignee"] is None


def test_deleting_project_deletes_tasks(client, admin, project, db_session):
    from app.models import Task

    create_task(client, admin[1], project["id"])
    client.delete(f"/api/projects/{project['id']}", headers=admin[1])
    assert db_session.query(Task).count() == 0
