"""Notification delivery abstraction for caregiver alerts."""

import logging
from datetime import UTC, datetime
from typing import Protocol

from app.models import CaregiverNotification
from app.models.enums import NotificationStatus

logger = logging.getLogger(__name__)


class NotificationDeliveryPort(Protocol):
    """Pluggable interface for delivering caregiver notifications."""

    @property
    def channel_name(self) -> str:
        """Delivery channel identifier."""
        ...

    def deliver(self, notification: CaregiverNotification) -> bool:
        """Attempt delivery of a notification and return True on success."""
        ...


class InAppNotificationDelivery:
    """Default in-application notification persistence and structured dispatch."""

    @property
    def channel_name(self) -> str:
        return "in_app"

    def deliver(self, notification: CaregiverNotification) -> bool:
        notification.delivery_channel = self.channel_name
        notification.delivery_status = NotificationStatus.SENT.value
        notification.delivered_at = datetime.now(UTC)
        logger.info(
            "Caregiver notification queued in-app: patient=%s type=%s reminder=%s",
            notification.patient_id,
            notification.notification_type,
            notification.reminder_id,
        )
        return True
