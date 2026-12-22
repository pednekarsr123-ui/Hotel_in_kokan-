from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel
from apps.waterpark.models import (
    WaterparkBooking, WaterparkPackage, WaterparkSlot,
)

from .models import Notification, Payment, PaymentReceipt, RefundRequest
from .notification_emails import send_notification_email
from .refund_utils import update_refund_from_provider
from .payment_utils import confirm_captured_payment


class WaterparkPaymentSurfaceTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="wp_surface_customer",
            email="wp-surface-customer@example.com",
            password="Strong-Test-Password-123!",
        )
        self.manager = User.objects.create_user(
            username="wp_surface_manager",
            email="wp-surface-manager@example.com",
            password="Strong-Test-Password-123!",
        )
        self.other_owner = User.objects.create_user(
            username="wp_surface_other_owner",
            email="wp-surface-other@example.com",
            password="Strong-Test-Password-123!",
        )
        Hotel.objects.create(
            name="Konkan Kinara",
            slug="konkan-kinara-shiroda",
            location="Shiroda, Sindhudurg",
            description="Waterpark permission test hotel.",
            owner=self.manager,
        )
        Hotel.objects.create(
            name="Rajgad Resort",
            slug="rajgad-resort",
            location="Malewad, Sindhudurg",
            description="Unrelated owner test hotel.",
            owner=self.other_owner,
        )
        self.package = WaterparkPackage.objects.create(
            name="Surface Test Package",
            slug="surface-test-package",
            description="Waterpark payment surface test.",
            price_per_person=Decimal("500.00"),
            is_active=True,
        )
        self.slot = WaterparkSlot.objects.create(
            date=timezone.localdate() + timedelta(days=3),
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
            status=WaterparkBooking.Status.CONFIRMED,
        )
        self.payment = Payment.objects.create(
            waterpark_booking=self.booking,
            user=self.customer,
            provider="razorpay",
            provider_order_id="order_wp_surface_test",
            provider_payment_id="pay_wp_surface_test",
            amount=Decimal("1000.00"),
            currency="INR",
            status="captured",
            method="upi",
            paid_at=timezone.now(),
        )
        self.client = APIClient()

    def history(self, user):
        self.client.force_authenticate(user=user)
        return self.client.get("/api/payments/history/")

    def test_customer_sees_waterpark_payment_details(self):
        response = self.history(self.customer)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        record = response.data["results"][0]
        self.assertEqual(record["booking_type"], "waterpark")
        self.assertEqual(record["waterpark_booking_id"], self.booking.pk)
        self.assertEqual(record["package_name"], self.package.name)
        self.assertEqual(record["ticket_count"], 2)

    def test_waterpark_manager_sees_waterpark_payment(self):
        response = self.history(self.manager)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_unrelated_hotel_owner_does_not_see_waterpark_payment(self):
        response = self.history(self.other_owner)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_successful_waterpark_capture_notifies_manager(self):
        self.booking.status = WaterparkBooking.Status.AWAITING_PAYMENT
        self.booking.reservation_expires_at = timezone.now() + timedelta(hours=1)
        self.booking.save(update_fields=["status", "reservation_expires_at"])
        self.payment.status = "created"
        self.payment.provider_payment_id = None
        self.payment.save(update_fields=["status", "provider_payment_id"])

        confirm_captured_payment(self.payment, {
            "id": "pay_wp_manager_notice",
            "order_id": self.payment.provider_order_id,
            "amount": 100000,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        })
        self.assertTrue(Notification.objects.filter(
            recipient=self.manager,
            waterpark_booking=self.booking,
            notification_type="payment_received",
        ).exists())

    def test_waterpark_booking_id_filter(self):
        self.client.force_authenticate(user=self.customer)
        response = self.client.get(
            "/api/payments/history/",
            {"waterpark_booking_id": str(self.booking.pk)},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_customer_and_manager_can_download_waterpark_receipt(self):
        PaymentReceipt.objects.create(
            payment=self.payment,
            receipt_number="HIK-WP-SURFACE-001",
            snapshot={
                "booking_type": "waterpark",
                "payment_id": self.payment.pk,
                "waterpark_booking_id": self.booking.pk,
                "waterpark_booking_reference": str(self.booking.reference),
                "provider": "razorpay",
                "provider_order_id": self.payment.provider_order_id,
                "provider_payment_id": self.payment.provider_payment_id,
                "payment_status": "captured",
                "amount_paid": "1000.00",
                "currency": "INR",
                "payment_method": "upi",
                "paid_at": timezone.now().isoformat(),
                "customer_name": self.customer.username,
                "customer_email": self.customer.email,
                "package_name": self.package.name,
                "visit_date": self.slot.date.isoformat(),
                "slot_start": self.slot.start_time.isoformat(),
                "slot_end": self.slot.end_time.isoformat(),
                "ticket_count": 2,
                "unit_price": "500.00",
                "booking_total": "1000.00",
            },
        )
        for user in (self.customer, self.manager):
            self.client.force_authenticate(user=user)
            response = self.client.get(f"/api/payments/{self.payment.pk}/receipt/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/pdf")
            self.assertTrue(response.content.startswith(b"%PDF"))

    def test_refunded_waterpark_payment_keeps_original_receipt_available(self):
        PaymentReceipt.objects.create(
            payment=self.payment,
            receipt_number="HIK-WP-SURFACE-003",
            snapshot={"booking_type": "waterpark", "amount_paid": "1000.00"},
        )
        self.payment.status = "refunded"
        self.payment.save(update_fields=["status"])
        self.client.force_authenticate(user=self.customer)
        response = self.client.get(f"/api/payments/{self.payment.pk}/receipt/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")

    def test_unrelated_owner_cannot_download_waterpark_receipt(self):
        PaymentReceipt.objects.create(
            payment=self.payment,
            receipt_number="HIK-WP-SURFACE-002",
            snapshot={"booking_type": "waterpark", "amount_paid": "1000.00"},
        )
        self.client.force_authenticate(user=self.other_owner)
        response = self.client.get(f"/api/payments/{self.payment.pk}/receipt/")
        self.assertEqual(response.status_code, 404)

    @override_settings(
        SEND_TRANSACTIONAL_NOTIFICATION_EMAILS=True,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="noreply@example.com",
    )
    def test_waterpark_notification_email_contains_waterpark_context(self):
        from django.core import mail

        notification = Notification.objects.create(
            recipient=self.customer,
            waterpark_booking=self.booking,
            notification_type="booking_confirmed",
            title="Waterpark Booking Confirmed",
            message="Your payment has been received.",
        )
        self.assertTrue(send_notification_email(notification.pk))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(str(self.booking.reference), mail.outbox[0].body)
        self.assertIn(self.package.name, mail.outbox[0].body)

    def test_waterpark_refund_completion_notification_uses_waterpark_relation(self):
        refund = RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("500.00"),
            reason="A valid waterpark refund test reason.",
            status="processing",
        )
        updated = update_refund_from_provider(refund, {
            "id": "rfnd_wp_surface_test",
            "payment_id": self.payment.provider_payment_id,
            "amount": 50000,
            "currency": "INR",
            "status": "processed",
        })
        self.assertEqual(updated.status, "succeeded")
        notification = Notification.objects.get(
            recipient=self.customer,
            notification_type="refund_succeeded",
        )
        self.assertEqual(notification.waterpark_booking_id, self.booking.pk)
        self.assertIsNone(notification.booking_id)

    @override_settings(
        RAZORPAY_LIVE_ENABLED=True,
        RAZORPAY_LIVE_KEY_ID="rzp_live_waterpark_testfixture",
        RAZORPAY_LIVE_KEY_SECRET="live-waterpark-placeholder",
        RAZORPAY_LIVE_WEBHOOK_SECRET="live-webhook-placeholder",
    )
    def test_waterpark_payments_remain_test_and_reject_live_credentials(self):
        from .payment_utils import (
            PaymentConfigurationError,
            get_checkout_provider_mode,
            get_razorpay_credentials,
            get_razorpay_webhook_secret,
            is_live_payment_eligible,
        )

        self.assertEqual(
            get_checkout_provider_mode(waterpark_booking=self.booking),
            "test",
        )

        self.payment.provider_mode = "live"
        self.payment.save(update_fields=["provider_mode"])

        self.assertFalse(is_live_payment_eligible(self.payment))

        with self.assertRaises(PaymentConfigurationError):
            get_razorpay_credentials(self.payment)

        with self.assertRaises(PaymentConfigurationError):
            get_razorpay_webhook_secret(self.payment)
