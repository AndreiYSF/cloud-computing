"""Builds the email for a notification message (pure functions, unit tested)."""

from datetime import datetime
from html import escape

SUBJECTS = {
    "TaskAssigned": "Ți-a fost asignat task-ul „{title}”",
    "DeadlineReminder": "Reminder: task-ul „{title}” are deadline mâine",
}

INTROS = {
    "TaskAssigned": "Ți-a fost asignat un task nou în proiectul <b>{project}</b>.",
    "DeadlineReminder": "Task-ul de mai jos din proiectul <b>{project}</b> are deadline în mai puțin de 24 de ore.",
}

REQUIRED = ("type", "taskTitle", "projectName", "recipientEmail", "link")


class InvalidMessage(ValueError):
    pass


def format_deadline(value: str | None) -> str:
    if not value:
        return "fără deadline"
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return moment.strftime("%d.%m.%Y %H:%M UTC")


def build_email(message: dict) -> dict:
    """Returns {"to", "subject", "plain", "html"} for a queue message."""
    missing = [key for key in REQUIRED if not message.get(key)]
    if missing:
        raise InvalidMessage(f"missing fields: {', '.join(missing)}")
    kind = message["type"]
    if kind not in SUBJECTS:
        raise InvalidMessage(f"unknown message type: {kind}")

    title = message["taskTitle"]
    project = message["projectName"]
    name = message.get("recipientName") or message["recipientEmail"]
    deadline = format_deadline(message.get("deadline"))
    link = message["link"]

    subject = SUBJECTS[kind].format(title=title)
    intro_html = INTROS[kind].format(project=escape(project))
    intro_plain = intro_html.replace("<b>", "").replace("</b>", "")

    plain = (
        f"Salut, {name}!\n\n{intro_plain}\n\n"
        f"Task: {title}\nDeadline: {deadline}\n\nDeschide task-ul: {link}\n\n— TaskFlow"
    )
    html = f"""<div style="font-family:Segoe UI,Arial,sans-serif;max-width:520px;color:#1b2130">
  <p>Salut, {escape(name)}!</p>
  <p>{intro_html}</p>
  <table style="border-collapse:collapse;margin:12px 0">
    <tr><td style="padding:4px 12px 4px 0;color:#667085">Task</td><td><b>{escape(title)}</b></td></tr>
    <tr><td style="padding:4px 12px 4px 0;color:#667085">Deadline</td><td>{escape(deadline)}</td></tr>
  </table>
  <p><a href="{escape(link, quote=True)}" style="display:inline-block;background:#2f5bea;color:#fff;padding:10px 16px;border-radius:8px;text-decoration:none">Deschide task-ul</a></p>
  <p style="color:#667085;font-size:12px">TaskFlow · email trimis automat</p>
</div>"""
    return {"to": message["recipientEmail"], "subject": subject, "plain": plain, "html": html}
