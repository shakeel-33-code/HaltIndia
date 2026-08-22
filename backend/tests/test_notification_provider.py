from nomadgrid.notifications.provider import (
    FakeNotificationProvider,
    NotificationDeliveryRequest,
    NotificationProviderError,
)


def test_fake_notification_provider_can_fail_once_then_succeed() -> None:
    provider = FakeNotificationProvider(fail_first_attempt=True)
    request = NotificationDeliveryRequest(
        notification_id="notification-1",
        recipient_user_id="user-1",
        title="Test",
        body="Test body",
    )
    try:
        provider.send(request)
    except NotificationProviderError:
        pass
    else:
        raise AssertionError("first fake delivery must fail")
    provider.send(request)
