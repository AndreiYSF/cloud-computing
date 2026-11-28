import pytest

from email_content import InvalidMessage, build_email

MESSAGE = {
    "type": "TaskAssigned",
    "taskId": 42,
    "taskTitle": "Configurare <PE>",
    "projectName": "Cloud & Co",
    "recipientEmail": "ana@example.com",
    "recipientName": "Ana",
    "deadline": "2027-01-10T12:00:00Z",
    "link": "https://app.example.net/tasks/42",
}


def test_task_assigned_email():
    email = build_email(MESSAGE)
    assert email["to"] == "ana@example.com"
    assert email["subject"] == "Ți-a fost asignat task-ul „Configurare <PE>”"
    assert "10.01.2027 12:00 UTC" in email["plain"]
    assert "https://app.example.net/tasks/42" in email["plain"]
    # user-provided text is escaped in the HTML version
    assert "Configurare &lt;PE&gt;" in email["html"]
    assert "Cloud &amp; Co" in email["html"]


def test_reminder_without_deadline_text():
    email = build_email({**MESSAGE, "type": "DeadlineReminder", "deadline": None})
    assert email["subject"].startswith("Reminder")
    assert "fără deadline" in email["plain"]


@pytest.mark.parametrize("change", [{"recipientEmail": None}, {"type": "Other"}, {"link": ""}])
def test_invalid_messages(change):
    with pytest.raises(InvalidMessage):
        build_email({**MESSAGE, **change})
