from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Booking, Notification


def get_payment_hold_minutes():
    try:
        minutes = int(settings.BOOKING_PAYMENT_HOLD_MINUTES)
    except (TypeError, ValueError):
        minutes = 720

    return max(minutes, 1)


def expire_booking_holds():
    now = timezone.now()
    expired_count = 0

    with transaction.atomic():
        bookings = list(
            Booking.objects.select_for_update()
            .select_related("hotel", "user")
            .filter(
                status="awaiting_payment",
                hold_expires_at__isnull=False,
                hold_expires_at__lte=now
            )
            .order_by("id")
        )

        for booking in bookings:
            booking.status = "expired"
            booking.save(update_fields=["status"])

            Notification.objects.create(
                recipient=booking.user,
                booking=booking,
                notification_type="booking_expired",
                title="Payment Time Expired",
                message=(
                    f"The payment time for booking #{booking.id} at "
                    f"{booking.hotel.name} has expired. "
                    "The room is no longer held for this booking. "
                    "You may submit a new booking request."
                )
            )

            expired_count += 1

    return expired_count
