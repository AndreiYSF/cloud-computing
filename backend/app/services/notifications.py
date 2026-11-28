"""Publishing of notification events to the Service Bus queue.

The API never sends emails itself: it puts a self-contained message on the
`notifications` queue and the Azure Function (functions/) turns it into an email.
"""

import json
import logging
from datetime import UTC, datetime
from functools import lru_cache
from typing import Protocol

from app.config import get_settings

logger = logging.getLogger("taskflow.notifications")


class Notifier(Protocol):
    def publish(self, message: dict) -> None: ...

    def schedule(self, message: dict, enqueue_at: datetime) -> int | None:
        """Schedules a message; returns its sequence number (used to cancel it)."""
        ...

    def cancel(self, sequence_number: int) -> None: ...


class LoggingNotifier:
    """Local development: no Service Bus, messages are logged and kept in memory."""

    def __init__(self) -> None:
        self.published: list[dict] = []
        self.scheduled: dict[int, tuple[dict, datetime]] = {}
        self._next_seq = 1

    def publish(self, message: dict) -> None:
        self.published.append(message)
        logger.info("notification (not sent, no Service Bus): %s", message)

    def schedule(self, message: dict, enqueue_at: datetime) -> int | None:
        seq = self._next_seq
        self._next_seq += 1
        self.scheduled[seq] = (message, enqueue_at)
        logger.info("scheduled notification #%s for %s: %s", seq, enqueue_at, message)
        return seq

    def cancel(self, sequence_number: int) -> None:
        self.scheduled.pop(sequence_number, None)


class ServiceBusNotifier:
    def __init__(self, fully_qualified_namespace: str, queue: str, client_id: str) -> None:
        from azure.identity import DefaultAzureCredential
        from azure.servicebus import ServiceBusClient

        credential = DefaultAzureCredential(managed_identity_client_id=client_id or None)
        self._client = ServiceBusClient(fully_qualified_namespace, credential)
        self._queue = queue

    @staticmethod
    def _message(message: dict):
        from azure.servicebus import ServiceBusMessage

        return ServiceBusMessage(
            json.dumps(message),
            content_type="application/json",
            subject=message.get("type"),
        )

    def publish(self, message: dict) -> None:
        with self._client.get_queue_sender(self._queue) as sender:
            sender.send_messages(self._message(message))

    def schedule(self, message: dict, enqueue_at: datetime) -> int | None:
        with self._client.get_queue_sender(self._queue) as sender:
            (seq,) = sender.schedule_messages(self._message(message), enqueue_at.replace(tzinfo=UTC))
            return int(seq)

    def cancel(self, sequence_number: int) -> None:
        with self._client.get_queue_sender(self._queue) as sender:
            sender.cancel_scheduled_messages(sequence_number)


@lru_cache
def get_notifier() -> Notifier:
    settings = get_settings()
    if settings.servicebus_namespace:
        return ServiceBusNotifier(
            settings.servicebus_namespace, settings.servicebus_queue, settings.azure_client_id
        )
    return LoggingNotifier()
