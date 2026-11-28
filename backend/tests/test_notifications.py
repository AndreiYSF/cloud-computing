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


FAR = "2099-01-10T12:00:00Z"


def _create(client, admin, project, **fields):
    return client.post(f"/api/projects/{project['id']}/tasks", json={"title": "x", **fields}, headers=admin[1]).json()


def test_reminder_scheduled_24h_before_deadline(client, admin, member, project, notifier):
    ana, _ = member
    _create(client, admin, project, assignee_id=ana["id"], deadline=FAR)
    [(message, fire_at)] = notifier.scheduled.values()
    assert message["type"] == "DeadlineReminder"
    assert message["recipientEmail"] == "ana@example.com"
    assert fire_at.isoformat() == "2099-01-09T12:00:00"


def test_no_reminder_when_deadline_is_close_or_missing(client, admin, member, project, notifier):
    from datetime import UTC, datetime, timedelta

    ana, _ = member
    soon = (datetime.now(UTC) + timedelta(hours=5)).isoformat()
    _create(client, admin, project, assignee_id=ana["id"], deadline=soon)
    _create(client, admin, project, assignee_id=ana["id"])
    _create(client, admin, project, deadline=FAR)
    assert notifier.scheduled == {}


def test_reminder_cancelled_when_done_and_rescheduled_on_changes(client, admin, member, other_member, project, notifier):
    ana, ana_headers = member
    bogdan, _ = other_member
    task = _create(client, admin, project, assignee_id=ana["id"], deadline=FAR)
    url = f"/api/tasks/{task['id']}"

    client.patch(url, json={"deadline": "2099-02-01T08:00:00Z"}, headers=admin[1])
    [(message, fire_at)] = notifier.scheduled.values()
    assert fire_at.isoformat() == "2099-01-31T08:00:00"

    client.patch(url, json={"assignee_id": bogdan["id"]}, headers=admin[1])
    [(message, _)] = notifier.scheduled.values()
    assert message["recipientEmail"] == "bogdan@example.com"

    client.patch(url, json={"title": "only title"}, headers=admin[1])
    assert len(notifier.scheduled) == 1

    client.patch(url, json={"status": "done"}, headers=admin[1])
    assert notifier.scheduled == {}

    client.patch(url, json={"status": "in_progress"}, headers=admin[1])
    assert len(notifier.scheduled) == 1


def test_reminder_cancelled_on_delete_and_member_removal(client, admin, member, project, notifier):
    ana, _ = member
    first = _create(client, admin, project, assignee_id=ana["id"], deadline=FAR)
    _create(client, admin, project, assignee_id=ana["id"], deadline=FAR)
    assert len(notifier.scheduled) == 2

    client.delete(f"/api/tasks/{first['id']}", headers=admin[1])
    assert len(notifier.scheduled) == 1

    client.delete(f"/api/projects/{project['id']}/members/{ana['id']}", headers=admin[1])
    assert notifier.scheduled == {}


def test_reminders_cancelled_when_project_deleted(client, admin, member, project, notifier):
    ana, _ = member
    _create(client, admin, project, assignee_id=ana["id"], deadline=FAR)
    client.delete(f"/api/projects/{project['id']}", headers=admin[1])
    assert notifier.scheduled == {}
