from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from rest_framework.test import APITestCase

from apps.hotels.models import Hotel, Room
from apps.bookings.models import Booking, Notification, Payment

User = get_user_model()


class BookingNotificationTests(APITestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            username="notification_owner",
            email="notification_owner@example.com",
            password="TestPassword123!"
        )

        self.other_owner = User.objects.create_user(
            username="other_owner",
            email="other_owner@example.com",
            password="TestPassword123!"
        )

        self.customer = User.objects.create_user(
            username="notification_customer",
            email="notification_customer@example.com",
            password="TestPassword123!"
        )

        self.hotel = Hotel.objects.create(
            owner=self.owner,
            name="Notification Hotel",
            slug="notification-hotel",
            location="Shiroda",
            description="Notification test hotel"
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Test Room",
            price_per_night=1500,
            max_guests=2,
            total_rooms=2
        )

        self.booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=date.today() + timedelta(days=5),
            check_out=date.today() + timedelta(days=7),
            guests=2
        )

    def test_booking_request_notifies_correct_owner(self):
        self.client.force_authenticate(self.customer)

        response = self.client.post(
            "/api/bookings/",
            {
                "hotel": self.hotel.id,
                "room": self.room.id,
                "check_in": str(date.today() + timedelta(days=10)),
                "check_out": str(date.today() + timedelta(days=12)),
                "guests": 2
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        notification = Notification.objects.get(
            booking_id=response.data["id"]
        )

        self.assertEqual(notification.recipient, self.owner)
        self.assertEqual(
            notification.notification_type,
            "booking_request"
        )

    def test_owner_approval_creates_payment_hold_and_notifies_customer(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            f"/api/bookings/{self.booking.id}/approve/"
        )

        self.assertEqual(response.status_code, 200)

        self.booking.refresh_from_db()

        self.assertEqual(self.booking.status, "awaiting_payment")
        self.assertIsNotNone(self.booking.hold_expires_at)
        self.assertGreater(
            self.booking.hold_expires_at,
            timezone.now()
        )

        notification = Notification.objects.get(
            booking=self.booking,
            recipient=self.customer
        )

        self.assertEqual(
            notification.notification_type,
            "booking_approved"
        )

    def test_legacy_confirm_endpoint_now_approves_for_payment(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            f"/api/bookings/{self.booking.id}/confirm/"
        )

        self.assertEqual(response.status_code, 200)

        self.booking.refresh_from_db()

        self.assertEqual(self.booking.status, "awaiting_payment")
        self.assertIsNotNone(self.booking.hold_expires_at)

    def test_owner_rejection_notifies_customer(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            f"/api/bookings/{self.booking.id}/reject/"
        )

        self.assertEqual(response.status_code, 200)

        self.booking.refresh_from_db()

        self.assertEqual(self.booking.status, "rejected")
        self.assertIsNone(self.booking.hold_expires_at)

        notification = Notification.objects.get(
            booking=self.booking,
            recipient=self.customer
        )

        self.assertEqual(
            notification.notification_type,
            "booking_rejected"
        )

    def test_rejected_booking_releases_inventory(self):
        self.room.total_rooms = 1
        self.room.save(update_fields=["total_rooms"])

        self.client.force_authenticate(self.owner)

        self.client.post(
            f"/api/bookings/{self.booking.id}/reject/"
        )

        response = self.client.get(
            "/api/bookings/availability/",
            {
                "hotel": self.hotel.id,
                "room": self.room.id,
                "check_in": self.booking.check_in.isoformat(),
                "check_out": self.booking.check_out.isoformat()
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["available"])

    def test_other_owner_cannot_approve_booking(self):
        self.client.force_authenticate(self.other_owner)

        response = self.client.post(
            f"/api/bookings/{self.booking.id}/approve/"
        )

        self.assertEqual(response.status_code, 404)

        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "pending")

    def test_other_owner_cannot_reject_booking(self):
        self.client.force_authenticate(self.other_owner)

        response = self.client.post(
            f"/api/bookings/{self.booking.id}/reject/"
        )

        self.assertEqual(response.status_code, 404)

        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "pending")

    def test_customer_cannot_approve_own_booking(self):
        self.client.force_authenticate(self.customer)

        response = self.client.post(
            f"/api/bookings/{self.booking.id}/approve/"
        )

        self.assertEqual(response.status_code, 403)

        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "pending")

    def test_owner_cancellation_releases_payment_hold_and_notifies_customer(self):
        self.booking.status = "awaiting_payment"
        self.booking.hold_expires_at = timezone.now() + timedelta(minutes=30)
        self.booking.save(update_fields=["status", "hold_expires_at"])

        self.client.force_authenticate(self.owner)

        response = self.client.post(
            f"/api/bookings/{self.booking.id}/cancel/"
        )

        self.assertEqual(response.status_code, 200)

        self.booking.refresh_from_db()

        self.assertEqual(self.booking.status, "cancelled")
        self.assertIsNone(self.booking.hold_expires_at)

        notifications = Notification.objects.filter(
            booking=self.booking,
            recipient=self.customer,
            notification_type="booking_cancelled"
        )

        self.assertEqual(notifications.count(), 1)

    def assert_payment_status_blocks_cancellation(self, payment_status):
        self.booking.status = "awaiting_payment"
        self.booking.hold_expires_at = timezone.now() + timedelta(minutes=30)
        self.booking.save(update_fields=["status", "hold_expires_at"])

        payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            amount="100.00",
            currency="INR",
            status=payment_status
        )

        self.client.force_authenticate(self.owner)

        response = self.client.post(
            f"/api/bookings/{self.booking.id}/cancel/"
        )

        self.assertEqual(response.status_code, 409)

        self.booking.refresh_from_db()
        payment.refresh_from_db()

        self.assertEqual(self.booking.status, "awaiting_payment")
        self.assertIsNotNone(self.booking.hold_expires_at)
        self.assertEqual(payment.status, payment_status)

        self.assertFalse(
            Notification.objects.filter(
                booking=self.booking,
                notification_type="booking_cancelled"
            ).exists()
        )

    def test_owner_cannot_cancel_booking_with_captured_payment(self):
        self.assert_payment_status_blocks_cancellation("captured")

    def test_owner_cannot_cancel_booking_with_late_payment_under_review(self):
        self.assert_payment_status_blocks_cancellation("late_paid_review")

    def test_owner_cannot_cancel_booking_with_authorized_payment(self):
        self.assert_payment_status_blocks_cancellation("authorized")

    def test_owner_cannot_cancel_booking_with_captured_amount_mismatch(self):
        self.assert_payment_status_blocks_cancellation("amount_mismatch_review")

    def test_expired_payment_hold_is_released(self):
        self.booking.status = "awaiting_payment"
        self.booking.hold_expires_at = timezone.now() - timedelta(minutes=1)
        self.booking.save(update_fields=["status", "hold_expires_at"])

        self.client.force_authenticate(self.customer)

        response = self.client.get(
            "/api/bookings/availability/",
            {
                "hotel": self.hotel.id,
                "room": self.room.id,
                "check_in": self.booking.check_in.isoformat(),
                "check_out": self.booking.check_out.isoformat()
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["available"])

        self.booking.refresh_from_db()

        self.assertEqual(self.booking.status, "expired")

        self.assertTrue(
            Notification.objects.filter(
                booking=self.booking,
                recipient=self.customer,
                notification_type="booking_expired"
            ).exists()
        )

    def test_unexpired_payment_hold_blocks_inventory(self):
        self.room.total_rooms = 1
        self.room.save(update_fields=["total_rooms"])

        self.booking.status = "awaiting_payment"
        self.booking.hold_expires_at = (
            timezone.now() + timedelta(minutes=30)
        )
        self.booking.save(update_fields=[
            "status",
            "hold_expires_at"
        ])

        response = self.client.get(
            "/api/bookings/availability/",
            {
                "hotel": self.hotel.id,
                "room": self.room.id,
                "check_in": self.booking.check_in.isoformat(),
                "check_out": self.booking.check_out.isoformat()
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["available"])
        self.assertEqual(response.data["available_rooms"], 0)

    def test_pending_request_does_not_block_inventory(self):
        self.booking.status = "pending"
        self.booking.save(update_fields=["status"])

        response = self.client.get(
            "/api/bookings/availability/",
            {
                "hotel": self.hotel.id,
                "room": self.room.id,
                "check_in": self.booking.check_in.isoformat(),
                "check_out": self.booking.check_out.isoformat()
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["available"])

    def test_users_cannot_view_other_users_notifications(self):
        Notification.objects.create(
            recipient=self.owner,
            booking=self.booking,
            notification_type="booking_request",
            title="Private Notification",
            message="Private owner notification"
        )

        self.client.force_authenticate(self.other_owner)

        response = self.client.get("/api/notifications/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_customer_can_view_own_notification(self):
        notification = Notification.objects.create(
            recipient=self.customer,
            booking=self.booking,
            notification_type="booking_approved",
            title="Booking Approved",
            message="Your booking was approved."
        )

        self.client.force_authenticate(self.customer)

        response = self.client.get("/api/notifications/")

        self.assertEqual(response.status_code, 200)

        ids = [item["id"] for item in response.data]

        self.assertIn(notification.id, ids)

    def test_user_can_mark_own_notification_as_read(self):
        notification = Notification.objects.create(
            recipient=self.customer,
            booking=self.booking,
            notification_type="booking_approved",
            title="Booking Approved",
            message="Your booking was approved."
        )

        self.client.force_authenticate(self.customer)

        response = self.client.post(
            f"/api/notifications/{notification.id}/mark_read/"
        )

        self.assertEqual(response.status_code, 200)

        notification.refresh_from_db()

        self.assertTrue(notification.is_read)

    def test_user_cannot_mark_another_users_notification_as_read(self):
        notification = Notification.objects.create(
            recipient=self.owner,
            booking=self.booking,
            notification_type="booking_request",
            title="Private Notification",
            message="Private owner notification"
        )

        self.client.force_authenticate(self.customer)

        response = self.client.post(
            f"/api/notifications/{notification.id}/mark_read/"
        )

        self.assertEqual(response.status_code, 404)

        notification.refresh_from_db()

        self.assertFalse(notification.is_read)
