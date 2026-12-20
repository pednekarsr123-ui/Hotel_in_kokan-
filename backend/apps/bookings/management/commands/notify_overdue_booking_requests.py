from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.bookings.models import Booking, Notification


class Command(BaseCommand):
    help = "Notify hotel owners about booking requests overdue by 24 hours."

    def handle(self, *args, **options):
        now = timezone.now()

        booking_ids = list(
            Booking.objects.filter(
                status="pending",
                owner_response_due_at__isnull=False,
                owner_response_due_at__lte=now,
                owner_overdue_notified_at__isnull=True,
            )
            .order_by("id")
            .values_list("id", flat=True)
        )

        notified_count = 0
        skipped_owner_count = 0

        for booking_id in booking_ids:
            with transaction.atomic():
                try:
                    booking = (
                        Booking.objects.select_for_update(of=("self",))
                        .select_related("hotel", "hotel__owner")
                        .get(pk=booking_id)
                    )
                except Booking.DoesNotExist:
                    continue

                # Recheck after obtaining the database lock.
                if (
                    booking.status != "pending"
                    or booking.owner_response_due_at is None
                    or booking.owner_response_due_at > timezone.now()
                    or booking.owner_overdue_notified_at is not None
                ):
                    continue

                owner = booking.hotel.owner

                # Do not mark as notified if no owner is assigned.
                if owner is None:
                    skipped_owner_count += 1
                    continue

                due_at = timezone.localtime(
                    booking.owner_response_due_at
                ).strftime("%d %b %Y, %I:%M %p")

                Notification.objects.create(
                    recipient=owner,
                    booking=booking,
                    notification_type="booking_request_overdue",
                    title="Booking Request Response Overdue",
                    message=(
                        f"Booking request #{booking.id} for "
                        f"{booking.hotel.name} is still pending. "
                        f"The 24-hour response deadline was {due_at}. "
                        "Please review and accept or reject this request."
                    ),
                )

                booking.owner_overdue_notified_at = timezone.now()
                booking.save(
                    update_fields=["owner_overdue_notified_at"]
                )

                notified_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {notified_count} overdue owner notification(s)."
            )
        )

        if skipped_owner_count:
            self.stdout.write(
                self.style.WARNING(
                    f"Skipped {skipped_owner_count} booking(s) "
                    "because no hotel owner is assigned."
                )
            )
