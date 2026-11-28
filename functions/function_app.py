"""Azure Function: consumes the `notifications` queue and sends emails through ACS.

An exception makes Service Bus redeliver the message; after maxDeliveryCount (10)
it lands in the dead-letter queue. Malformed messages are logged and dropped.
"""

import json
import logging
import os

import azure.functions as func
from azure.communication.email import EmailClient

from email_content import InvalidMessage, build_email

app = func.FunctionApp()

_email_client: EmailClient | None = None


def email_client() -> EmailClient:
    global _email_client
    if _email_client is None:
        _email_client = EmailClient.from_connection_string(os.environ["ACS_CONNECTION_STRING"])
    return _email_client


@app.service_bus_queue_trigger(
    arg_name="msg", queue_name="%NOTIFICATIONS_QUEUE%", connection="ServiceBusConnection"
)
def send_notification(msg: func.ServiceBusMessage) -> None:
    try:
        message = json.loads(msg.get_body().decode("utf-8"))
        email = build_email(message)
    except (ValueError, InvalidMessage) as error:
        logging.error("Dropping invalid message %s: %s", msg.message_id, error)
        return

    poller = email_client().begin_send(
        {
            "senderAddress": os.environ["EMAIL_SENDER"],
            "recipients": {"to": [{"address": email["to"]}]},
            "content": {
                "subject": email["subject"],
                "plainText": email["plain"],
                "html": email["html"],
            },
        }
    )
    result = poller.result()
    logging.info(
        "Sent %s for task %s, status=%s",
        message.get("type"), message.get("taskId"), result.get("status"),
    )
