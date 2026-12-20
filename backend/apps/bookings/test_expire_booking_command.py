from datetime import date, timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.hotels.models import Hotel, Room
from apps.bookings.models import Booking, Notification

User = get_user_model()


class ExpireBookingCommandTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            username="expiry_test_owner",
            email="expiry_owner@example.com",
            password="TestPassword123!"
        )

        self.customer = User.objects.create_user(
            username="expiry_test_customer",
            email="expiry_customer@example.com",
            password="TestPassword123!"
        )

        self.hotel = Hotel.objects.create(
            owner=self.owner,
            name="Expiry Test Hotel",
            slug="expiry-test-hotel",
            location="Shiroda",
            description="Payment expiry test hotel"
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Expiry Test Room",
            price_per_night=1500,
            max_guests=2,
            total_rooms=2
        )

    def create_booking(self, status, hold_expires_at):
        return Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=date.today() + timedelta(days=5),
            check_out=date.today() + timedelta(days=7),
            guests=2,
            status=status,
            hold_expires_at=hold_expires_at
        )

    def run_expiry_command(self):
        output = StringIO()
        call_command("expire_booking_holds", stdout=output)
        return output.getvalue()

    def test_overdue_payment_hold_is_expired_and_customer_notified(self):
        booking = self.create_booking(
            status="awaiting_payment",
            hold_expires_at=timezone.now() - timedelta(minutes=5)
        )

        output = self.run_expiry_command()

        booking.refresh_from_db()

        self.assertEqual(booking.status, "expired")
        self.assertIsNotNone(booking.hold_expires_at)

        notification = Notification.objects.get(
            booking=booking,
            recipient=self.customer,
            notification_type="booking_expired"
        )

        self.assertEqual(
            notification.title,
            "Payment Time Expired"
        )
        self.assertIn(str(booking.id), notification.message)
        self.assertIn("Expired 1 booking", output)

    def test_unexpired_payment_hold_remains_unchanged(self):
        booking = self.create_booking(
            status="awaiting_payment",
            hold_expires_at=timezone.now() + timedelta(minutes=30)
        )

        self.run_expiry_command()

        booking.refresh_from_db()

        self.assertEqual(booking.status, "awaiting_payment")
        self.assertFalse(
            Notification.objects.filter(
                booking=booking,
                notification_type="booking_expired"
            ).exists()
        )

    def test_confirmed_booking_is_not_expired(self):
        booking = self.create_booking(
            status="confirmed",
            hold_expires_at=timezone.now() - timedelta(minutes=5)
        )

        self.run_expiry_command()

        booking.refresh_from_db()

        self.assertEqual(booking.status, "confirmed")
        self.assertFalse(
            Notification.objects.filter(
                booking=booking,
                notification_type="booking_expired"
            ).exists()
        )

    def test_running_command_twice_does_not_duplicate_notification(self):
        booking = self.create_booking(
            status="awaiting_payment",
            hold_expires_at=timezone.now() - timedelta(minutes=5)
        )

        self.run_expiry_command()
        self.run_expiry_command()

        booking.refresh_from_db()

        self.assertEqual(booking.status, "expired")
        self.assertEqual(
            Notification.objects.filter(
                booking=booking,
                recipient=self.customer,
                notification_type="booking_expired"
            ).count(),
            1
        )
