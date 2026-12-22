from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.hotels.models import Hotel, Room
from apps.bookings.models import Booking, Notification

User = get_user_model()


class BookingPaymentDeadlineTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="deadline_test_owner",
            email="deadline_owner@example.com",
            password="TestPassword123!",
        )
        self.customer = User.objects.create_user(
            username="deadline_test_customer",
            email="deadline_customer@example.com",
            password="TestPassword123!",
        )
        self.hotel = Hotel.objects.create(
            owner=self.owner,
            name="Deadline Test Hotel",
            slug="deadline-test-hotel",
            location="Shiroda",
            description="Payment deadline test hotel",
        )
        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Deadline Test Room",
            price_per_night=1500,
            max_guests=2,
            total_rooms=3,
            is_active=True,
        )
        self.client.force_authenticate(self.owner)

    def create_booking(self, check_in):
        return Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=check_in,
            check_out=check_in + timedelta(days=2),
            guests=2,
            room_count=1,
            status="pending",
        )

    def make_local_time(self, day, hour, minute=0):
        return timezone.make_aware(
            datetime.combine(day, time(hour=hour, minute=minute)),
            timezone.get_current_timezone(),
        )

    def test_checkin_more_than_six_days_away_gets_12_hour_deadline(self):
        today = timezone.localdate()
        fixed_now = self.make_local_time(today, 9)
        booking = self.create_booking(today + timedelta(days=10))

        with patch("apps.bookings.views.timezone.now", return_value=fixed_now):
            response = self.client.post(
                f"/api/bookings/{booking.pk}/approve/"
            )

        self.assertEqual(response.status_code, 200, response.data)
        booking.refresh_from_db()

        self.assertEqual(booking.status, "awaiting_payment")
        self.assertEqual(
            booking.hold_expires_at,
            fixed_now + timedelta(hours=12),
        )

        notification = Notification.objects.get(
            booking=booking,
            recipient=self.customer,
            notification_type="booking_approved",
        )
        self.assertIn("Complete payment by this deadline", notification.message)

    def test_checkin_six_days_away_gets_12_hour_deadline(self):
        today = timezone.localdate()
        fixed_now = self.make_local_time(today, 9)
        check_in = today + timedelta(days=6)
        booking = self.create_booking(check_in)

        expected_deadline = fixed_now + timedelta(hours=12)

        with patch("apps.bookings.views.timezone.now", return_value=fixed_now):
            response = self.client.post(
                f"/api/bookings/{booking.pk}/approve/"
            )

        self.assertEqual(response.status_code, 200, response.data)
        booking.refresh_from_db()

        self.assertEqual(booking.status, "awaiting_payment")
        self.assertEqual(booking.hold_expires_at, expected_deadline)

    def test_approval_after_ten_am_on_checkin_day_gets_12_hours(self):
        today = timezone.localdate()
        fixed_now = self.make_local_time(today, 10, 1)
        booking = self.create_booking(today)

        with patch("apps.bookings.views.timezone.now", return_value=fixed_now):
            response = self.client.post(
                f"/api/bookings/{booking.pk}/approve/"
            )

        self.assertEqual(response.status_code, 200, response.data)

        booking.refresh_from_db()
        self.assertEqual(booking.status, "awaiting_payment")
        self.assertEqual(
            booking.hold_expires_at,
            fixed_now + timedelta(hours=12),
        )

        self.assertTrue(
            Notification.objects.filter(
                booking=booking,
                notification_type="booking_approved",
            ).exists()
        )
