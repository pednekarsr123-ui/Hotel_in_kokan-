from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notification
from .notification_emails import send_notification_email
from .notification_sms import send_notification_sms


@receiver(post_save, sender=Notification, dispatch_uid="bookings.email_new_notification")
def email_new_notification(sender, instance, created, **kwargs):
    """Email newly-created notifications only after the DB commit succeeds."""
    if not created:
        return

    notification_id = instance.pk
    if getattr(settings, "SEND_TRANSACTIONAL_NOTIFICATION_EMAILS", False):
        transaction.on_commit(lambda: send_notification_email(notification_id))
    if getattr(settings, "SEND_TRANSACTIONAL_NOTIFICATION_SMS", False):
        transaction.on_commit(lambda: send_notification_sms(notification_id))
