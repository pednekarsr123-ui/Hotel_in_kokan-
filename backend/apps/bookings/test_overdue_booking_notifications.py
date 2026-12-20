from datetime import date, timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from django.contrib.auth import get_user_model

from apps.bookings.models import Booking, Notification
from apps.hotels.models import Hotel


User = get_user_model()


class OverdueBookingNotificationTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            username="overdue_test_owner",
            email="overdue_owner@example.com",
            password="TestPassword123!",
        )

        self.customer = User.objects.create_user(
            username="overdue_test_customer",
            email="overdue_customer@example.com",
            password="TestPassword123!",
        )

        self.hotel = Hotel.objects.create(
            owner=self.owner,
            name="Overdue Test Hotel",
            slug="overdue-test-hotel",
            location="Shiroda",
            description="Hotel for overdue notification tests",
        )

        self.booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            check_in=date.today() + timedelta(days=10),
            check_out=date.today() + timedelta(days=12),
            status="pending",
            owner_response_due_at=timezone.now() - timedelta(hours=1),
        )

    def run_overdue_command(self):
        output = StringIO()
        call_command(
            "notify_overdue_booking_requests",
            stdout=output,
        )
        return output.getvalue()

    def test_overdue_booking_notifies_assigned_owner(self):
        self.run_overdue_command()

        notification = Notification.objects.get(
            booking=self.booking,
            notification_type="booking_request_overdue",
        )

        self.assertEqual(notification.recipient, self.owner)

        self.booking.refresh_from_db()
        self.assertIsNotNone(self.booking.owner_overdue_notified_at)
        self.assertEqual(self.booking.status, "pending")

    def test_running_command_twice_does_not_duplicate_notification(self):
        self.run_overdue_command()
        self.run_overdue_command()

        count = Notification.objects.filter(
            booking=self.booking,
            notification_type="booking_request_overdue",
        ).count()

        self.assertEqual(count, 1)

    def test_booking_without_owner_is_skipped(self):
        hotel_without_owner = Hotel.objects.create(
            owner=None,
            name="Ownerless Test Hotel",
            slug="ownerless-test-hotel",
            location="Malvan",
            description="Hotel without an assigned owner",
        )

        booking_without_owner = Booking.objects.create(
            user=self.customer,
            hotel=hotel_without_owner,
            check_in=date.today() + timedelta(days=10),
            check_out=date.today() + timedelta(days=12),
            status="pending",
            owner_response_due_at=timezone.now() - timedelta(hours=1),
        )

        self.run_overdue_command()

        self.assertFalse(
            Notification.objects.filter(
                booking=booking_without_owner,
                notification_type="booking_request_overdue",
            ).exists()
        )

        booking_without_owner.refresh_from_db()
        self.assertIsNone(
            booking_without_owner.owner_overdue_notified_at
        )
        self.assertEqual(booking_without_owner.status, "pending")

    def test_booking_not_yet_overdue_is_ignored(self):
        self.booking.owner_response_due_at = (
            timezone.now() + timedelta(hours=2)
        )
        self.booking.save(update_fields=["owner_response_due_at"])

        self.run_overdue_command()

        self.assertFalse(
            Notification.objects.filter(
                booking=self.booking,
                notification_type="booking_request_overdue",
            ).exists()
        )

    def test_booking_that_is_no_longer_pending_is_ignored(self):
        self.booking.status = "rejected"
        self.booking.save(update_fields=["status"])

        self.run_overdue_command()

        self.assertFalse(
            Notification.objects.filter(
                booking=self.booking,
                notification_type="booking_request_overdue",
            ).exists()
        )

        self.booking.refresh_from_db()
        self.assertIsNone(self.booking.owner_overdue_notified_at)
