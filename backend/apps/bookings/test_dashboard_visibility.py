from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.hotels.models import Hotel, Room
from .models import (
    Booking,
    DashboardRecordVisibility,
    Notification,
    Payment,
    RefundRequest,
)

User = get_user_model()


class DashboardRecordVisibilityTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="visibility_customer",
            email="visibility_customer@example.com",
            password="Test-Password-123!",
        )
        self.owner = User.objects.create_user(
            username="visibility_owner",
            email="visibility_owner@example.com",
            password="Test-Password-123!",
        )
        self.other_customer = User.objects.create_user(
            username="visibility_other_customer",
            email="visibility_other_customer@example.com",
            password="Test-Password-123!",
        )
        self.hotel = Hotel.objects.create(
            owner=self.owner,
            name="Visibility Test Hotel",
            slug="visibility-test-hotel",
            location="Shiroda",
            description="Hotel for dashboard visibility tests.",
        )
        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Test Room",
            price_per_night=Decimal("1500.00"),
            max_guests=2,
            total_rooms=4,
        )
        self.booking = self.make_booking("cancelled")
        self.active_booking = self.make_booking("pending")
        self.payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            provider="razorpay",
            provider_order_id="visibility_order_1",
            amount=Decimal("1000.00"),
            currency="INR",
            status="captured",
        )
        self.refund = RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("500.00"),
            reason="Test refund reason for visibility.",
            status="succeeded",
        )
        self.active_refund = RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("100.00"),
            reason="Another test refund reason.",
            status="pending",
        )
        self.notification = Notification.objects.create(
            recipient=self.customer,
            booking=self.booking,
            notification_type="booking_cancelled",
            title="Booking cancelled",
            message="Your booking was cancelled.",
        )
        self.owner_notification = Notification.objects.create(
            recipient=self.owner,
            booking=self.booking,
            notification_type="booking_request",
            title="Booking update",
            message="A booking update is available.",
        )

    def make_booking(self, booking_status):
        return Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=date.today() + timedelta(days=5),
            check_out=date.today() + timedelta(days=7),
            guests=2,
            room_count=1,
            total_amount=Decimal("3000.00"),
            advance_amount=Decimal("1500.00"),
            balance_amount=Decimal("1500.00"),
            status=booking_status,
        )

    def hide(self, user, record_type, record_id):
        self.client.force_authenticate(user=user)
        return self.client.post(
            "/api/dashboard/hide-record/",
            {"record_type": record_type, "record_id": record_id},
            format="json",
        )

    def test_customer_can_hide_own_notification_only(self):
        response = self.hide(
            self.customer, "notification", self.notification.id
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            Notification.objects.filter(pk=self.notification.id).exists()
        )
        self.client.force_authenticate(self.customer)
        customer_notifications = self.client.get("/api/notifications/")
        self.assertNotIn(
            self.notification.id,
            [item["id"] for item in customer_notifications.data],
        )
        self.client.force_authenticate(self.owner)
        owner_notifications = self.client.get("/api/notifications/")
        owner_notification_ids = [item["id"] for item in owner_notifications.data]
        self.assertNotIn(self.notification.id, owner_notification_ids)
        self.assertIn(self.owner_notification.id, owner_notification_ids)
        self.assertTrue(
            DashboardRecordVisibility.objects.filter(
                user=self.customer,
                record_type="notification",
                record_id=self.notification.id,
            ).exists()
        )

    def test_customer_can_hide_terminal_booking_but_record_is_preserved(self):
        response = self.hide(self.customer, "booking", self.booking.id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Booking.objects.filter(pk=self.booking.id).exists())

        self.client.force_authenticate(self.customer)
        customer_list = self.client.get("/api/bookings/")
        self.assertNotIn(
            self.booking.id,
            [item["id"] for item in customer_list.data],
        )

        self.client.force_authenticate(self.owner)
        owner_list = self.client.get("/api/bookings/owner_bookings/")
        self.assertIn(
            self.booking.id,
            [item["id"] for item in owner_list.data],
        )

    def test_active_booking_cannot_be_hidden_by_owner_or_customer(self):
        for user in (self.customer, self.owner):
            response = self.hide(user, "booking", self.active_booking.id)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_owner_can_hide_terminal_booking_without_hiding_customer_view(self):
        response = self.hide(self.owner, "booking", self.booking.id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(self.owner)
        owner_list = self.client.get("/api/bookings/owner_bookings/")
        self.assertNotIn(
            self.booking.id,
            [item["id"] for item in owner_list.data],
        )

        self.client.force_authenticate(self.customer)
        customer_list = self.client.get("/api/bookings/")
        self.assertIn(
            self.booking.id,
            [item["id"] for item in customer_list.data],
        )

    def test_payment_visibility_is_per_user_and_payment_is_preserved(self):
        response = self.hide(self.customer, "payment", self.payment.id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Payment.objects.filter(pk=self.payment.id).exists())

        self.client.force_authenticate(self.customer)
        customer_history = self.client.get("/api/payments/history/")
        self.assertEqual(customer_history.data["count"], 0)

        self.client.force_authenticate(self.owner)
        owner_history = self.client.get("/api/payments/history/")
        self.assertEqual(owner_history.data["count"], 1)

    def test_owner_hiding_payment_history_does_not_hide_reservation_payment_status(self):
        response = self.hide(self.owner, "payment", self.payment.id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(self.owner)
        owner_history = self.client.get("/api/payments/history/")
        self.assertEqual(owner_history.data["count"], 0)

        owner_bookings = self.client.get("/api/bookings/owner_bookings/")
        visible_booking = next(
            item for item in owner_bookings.data
            if item["id"] == self.booking.id
        )
        self.assertEqual(visible_booking["latest_payment_status"], "captured")
        self.assertEqual(visible_booking["latest_payment_id"], self.payment.id)

    def test_terminal_refund_can_be_hidden_without_deleting_refund(self):
        response = self.hide(self.customer, "refund", self.refund.id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(RefundRequest.objects.filter(pk=self.refund.id).exists())
        self.refund.refresh_from_db()
        self.assertEqual(self.refund.status, "succeeded")

        self.client.force_authenticate(self.customer)
        customer_refunds = self.client.get("/api/payments/refunds/")
        self.assertNotIn(
            self.refund.id,
            [item["id"] for item in customer_refunds.data],
        )

        self.client.force_authenticate(self.owner)
        owner_refunds = self.client.get("/api/payments/refunds/")
        self.assertIn(
            self.refund.id,
            [item["id"] for item in owner_refunds.data],
        )

    def test_active_refund_cannot_be_hidden(self):
        response = self.hide(
            self.customer, "refund", self.active_refund.id
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_reviews_are_not_a_supported_clear_record_type(self):
        response = self.hide(self.customer, "review", 1)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_user_cannot_hide_another_users_notification(self):
        response = self.hide(
            self.other_customer, "notification", self.notification.id
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
