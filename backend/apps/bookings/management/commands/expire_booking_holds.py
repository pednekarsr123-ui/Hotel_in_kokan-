from django.core.management.base import BaseCommand

from apps.bookings.hold_utils import expire_booking_holds


class Command(BaseCommand):
    help = "Expire payment holds whose deadlines have passed."

    def handle(self, *args, **options):
        count = expire_booking_holds()

        self.stdout.write(
            self.style.SUCCESS(
                f"Expired {count} booking payment hold(s)."
            )
        )