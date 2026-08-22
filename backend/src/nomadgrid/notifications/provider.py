from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class NotificationDeliveryRequest:
    notification_id: str
    recipient_user_id: str
    title: str
    body: str


class NotificationProviderError(RuntimeError):
    pass


class NotificationProvider(Protocol):
    name: str

    def send(self, request: NotificationDeliveryRequest) -> None:
        ...


class FakeNotificationProvider:
    name = "fake"

    def __init__(self, *, fail_first_attempt: bool = False) -> None:
        self.fail_first_attempt = fail_first_attempt
        self._attempts: dict[str, int] = {}

    def send(self, request: NotificationDeliveryRequest) -> None:
        attempts = self._attempts.get(request.notification_id, 0) + 1
        self._attempts[request.notification_id] = attempts
        if self.fail_first_attempt and attempts == 1:
            raise NotificationProviderError("fake_delivery_failed")
