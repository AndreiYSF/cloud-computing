import pytest


@pytest.fixture
def project(client, admin, member, other_member):
    project = client.post("/api/projects", json={"name": "Cloud"}, headers=admin[1]).json()
    for user, _ in (member, other_member):
        client.post(f"/api/projects/{project['id']}/members/{user['id']}", headers=admin[1])
    return project


def test_task_assigned_published_on_create(client, admin, member, project, notifier):
    ana, _ = member
    task = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "PE", "assignee_id": ana["id"], "deadline": "2027-01-10T12:00:00Z"},
        headers=admin[1],
    ).json()

    assert notifier.published == [
        {
            "type": "TaskAssigned",
            "taskId": task["id"],
            "taskTitle": "PE",
            "projectName": "Cloud",
            "recipientEmail": "ana@example.com",
            "recipientName": "Ana",
            "deadline": "2027-01-10T12:00:00Z",
            "link": f"http://localhost:5173/tasks/{task['id']}",
        }
    ]


def test_no_message_without_assignee_or_on_unrelated_change(client, admin, member, project, notifier):
    ana, _ = member
    task = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "x"}, headers=admin[1]).json()
    assert notifier.published == []

    client.patch(f"/api/tasks/{task['id']}", json={"assignee_id": ana["id"]}, headers=admin[1])
    client.patch(f"/api/tasks/{task['id']}", json={"title": "y"}, headers=admin[1])
    assert [m["type"] for m in notifier.published] == ["TaskAssigned"]


def test_reassignment_notifies_new_assignee(client, admin, member, other_member, project, notifier):
    ana, _ = member
    bogdan, _ = other_member
    task = client.post(
        f"/api/projects/{project['id']}/tasks", json={"title": "x", "assignee_id": ana["id"]}, headers=admin[1]
    ).json()
    client.patch(f"/api/tasks/{task['id']}", json={"assignee_id": bogdan["id"]}, headers=admin[1])
    assert [m["recipientEmail"] for m in notifier.published] == ["ana@example.com", "bogdan@example.com"]


def test_publish_failure_does_not_break_request(client, admin, member, project, notifier):
    def boom(message):
        raise RuntimeError("Service Bus down")

    notifier.publish = boom
    ana, _ = member
    response = client.post(
        f"/api/projects/{project['id']}/tasks", json={"title": "x", "assignee_id": ana["id"]}, headers=admin[1]
    )
    assert response.status_code == 201
