import logging

from django.conf import settings
from django.core.mail import send_mail

from .models import Notification

logger = logging.getLogger(__name__)


def send_notification_email(notification_id):
    """Send a committed hotel or waterpark notification as best-effort email."""
    if not getattr(settings, "SEND_TRANSACTIONAL_NOTIFICATION_EMAILS", False):
        return False

    try:
        notification = Notification.objects.select_related(
            "recipient", "booking", "booking__hotel",
            "waterpark_booking", "waterpark_booking__package",
            "waterpark_booking__slot", "hall_booking",
            "hall_booking__hall", "hall_booking__slot",
        ).get(pk=notification_id)
    except Notification.DoesNotExist:
        return False

    recipient_email = (notification.recipient.email or "").strip()
    if not recipient_email:
        return False

    if notification.waterpark_booking_id:
        booking = notification.waterpark_booking
        context = (
            f"Waterpark booking: {booking.reference}\n"
            f"Package: {booking.package.name}\n"
            f"Visit date: {booking.slot.date}\n"
        )
    elif notification.booking_id:
        booking = notification.booking
        context = (
            f"Booking: #{booking.pk}\n"
            f"Hotel: {booking.hotel.name}\n"
        )
    elif notification.hall_booking_id:
        booking = notification.hall_booking
        context = (
            f"Wedding Hall booking: #{booking.pk}\n"
            f"Venue: {booking.hall.hotel.name} - {booking.hall.title}\n"
            f"Event: {booking.event_type}\n"
            f"Date: {booking.slot.date}\n"
        )
    else:
        # The model constraint normally prevents this; fail closed if legacy
        # or manually corrupted data is encountered.
        logger.warning("Notification %s has no booking relation.", notification.pk)
        return False

    subject = f"Hotel in Konkan: {notification.title}"
    message = (
        f"Hello {notification.recipient.username},\n\n"
        f"{notification.message}\n\n"
        f"{context}\n"
        "Sign in to your Hotel in Konkan account to view the latest details.\n\n"
        "Hotel in Konkan"
    )

    try:
        sent = send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [recipient_email],
            fail_silently=False,
        )
    except Exception as exc:
        logger.warning(
            "Notification email delivery failed for notification_id=%s (%s).",
            notification.pk,
            type(exc).__name__,
        )
        return False

    if sent != 1:
        logger.warning(
            "Notification email was not accepted for notification_id=%s.",
            notification.pk,
        )
        return False
    return True
