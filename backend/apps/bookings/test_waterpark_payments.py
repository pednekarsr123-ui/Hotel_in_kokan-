from datetime import timedelta, time
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.waterpark.models import (
    WaterparkBooking,
    WaterparkPackage,
    WaterparkSettings,
    WaterparkSlot,
)

from .models import Payment, PaymentReceipt, Notification
from .payment_utils import confirm_captured_payment


class WaterparkPaymentCaptureTests(TestCase):
    def setUp(self):
        User = get_user_model()

        self.customer = User.objects.create_user(
            username="waterpark_payment_customer",
            email="waterpark_payment@example.com",
            password="Strong-Test-Password-123!",
        )

        self.package = WaterparkPackage.objects.create(
            name="Payment Test Package",
            slug="payment-test-package",
            description="Payment integration test",
            price_per_person=Decimal("500.00"),
            is_active=True,
        )

        WaterparkSettings.objects.create(
            pk=1,
            booking_enabled=True,
            pending_request_expiry_hours=6,
        )

        self.slot = WaterparkSlot.objects.create(
            date=timezone.localdate() + timedelta(days=2),
            start_time=time(10, 0),
            end_time=time(12, 0),
            max_people=20,
            max_groups=8,
            is_active=True,
        )

        self.booking = WaterparkBooking.objects.create(
            customer=self.customer,
            package=self.package,
            slot=self.slot,
            ticket_count=2,
            unit_price=Decimal("500.00"),
            total_amount=Decimal("1000.00"),
            status=WaterparkBooking.Status.AWAITING_PAYMENT,
            reservation_expires_at=timezone.now() + timedelta(hours=10),
        )

        self.payment = Payment.objects.create(
            waterpark_booking=self.booking,
            user=self.customer,
            provider_order_id="order_waterpark_test_123",
            amount=Decimal("1000.00"),
            currency="INR",
            receipt="waterpark-test-receipt",
            status="created",
        )

    def captured_provider_data(self):
        return {
            "id": "pay_waterpark_test_123",
            "order_id": "order_waterpark_test_123",
            "amount": 100000,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        }

    def test_successful_capture_confirms_booking_and_creates_receipt(self):
        result = confirm_captured_payment(
            self.payment,
            self.captured_provider_data(),
        )

        self.booking.refresh_from_db()
        self.payment.refresh_from_db()

        self.assertEqual(result.status, "captured")
        self.assertEqual(self.payment.status, "captured")
        self.assertEqual(
            self.booking.status,
            WaterparkBooking.Status.CONFIRMED,
        )

        receipt = PaymentReceipt.objects.get(payment=self.payment)
        self.assertTrue(receipt.receipt_number.startswith("HIK-WP-"))
        self.assertEqual(receipt.snapshot["booking_type"], "waterpark")
        self.assertEqual(receipt.snapshot["ticket_count"], 2)
        self.assertEqual(receipt.snapshot["package_name"], self.package.name)

        self.assertEqual(
            Notification.objects.filter(
                waterpark_booking=self.booking,
                notification_type="booking_confirmed",
            ).count(),
            1,
        )

    def test_duplicate_capture_does_not_duplicate_receipt_or_notification(self):
        provider_data = self.captured_provider_data()

        confirm_captured_payment(self.payment, provider_data)
        confirm_captured_payment(self.payment, provider_data)

        self.assertEqual(
            PaymentReceipt.objects.filter(payment=self.payment).count(),
            1,
        )

        self.assertEqual(
            Notification.objects.filter(
                waterpark_booking=self.booking,
                notification_type="booking_confirmed",
            ).count(),
            1,
        )

        self.booking.refresh_from_db()
        self.assertEqual(
            self.booking.status,
            WaterparkBooking.Status.CONFIRMED,
        )

    def test_late_capture_requires_review_and_does_not_confirm_booking(self):
        self.booking.reservation_expires_at = (
            timezone.now() - timedelta(minutes=1)
        )
        self.booking.save(update_fields=["reservation_expires_at"])

        result = confirm_captured_payment(
            self.payment,
            self.captured_provider_data(),
        )

        self.booking.refresh_from_db()
        self.payment.refresh_from_db()

        self.assertEqual(result.status, "late_paid_review")
        self.assertEqual(self.payment.status, "late_paid_review")
        self.assertEqual(
            self.booking.status,
            WaterparkBooking.Status.AWAITING_PAYMENT,
        )

        self.assertFalse(
            PaymentReceipt.objects.filter(payment=self.payment).exists()
        )

        self.assertEqual(
            Notification.objects.filter(
                waterpark_booking=self.booking,
                notification_type="payment_review",
            ).count(),
            1,
        )
