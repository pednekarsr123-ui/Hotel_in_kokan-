import hashlib
import hmac
import json

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room

from .models import Booking, Payment, PaymentWebhookEvent, Notification
from .payment_utils import confirm_captured_payment


class PaymentPhaseSixTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="paymentcustomer",
            email="paymentcustomer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.owner = User.objects.create_user(
            username="paymentowner",
            email="paymentowner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.hotel = Hotel.objects.create(
            name="Payment Test Hotel",
            slug="konkan-kinara-shiroda",
            location="Konkan",
            owner=self.owner
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Test Room",
            price_per_night=Decimal("2000.00"),
            max_guests=2,
            total_rooms=3,
            is_active=True
        )

        self.booking = Booking.objects.create(
            user=self.user,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-01-10",
            check_out="2030-01-13",
            guests=2,
            room_count=2,
            total_amount=Decimal("12000.00"),
            advance_amount=Decimal("6000.00"),
            balance_amount=Decimal("6000.00"),
            status="awaiting_payment",
            hold_expires_at=timezone.now() + timedelta(minutes=30),
        )

        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def make_payment(self, status="created"):
        return Payment.objects.create(
            booking=self.booking,
            user=self.user,
            provider_order_id="order_test_123",
            amount=Decimal("6000.00"),
            currency="INR",
            receipt="test-receipt",
            status=status,
        )

    def captured_provider_data(self):
        return {
            "id": "pay_test_123",
            "order_id": "order_test_123",
            "amount": 600000,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        }

    def test_booking_has_expected_advance_amount(self):
        self.assertEqual(self.booking.total_amount, Decimal("12000.00"))
        self.assertEqual(self.booking.advance_amount, Decimal("6000.00"))
        self.assertEqual(self.booking.balance_amount, Decimal("6000.00"))

    def test_customer_cannot_create_payment_for_another_booking(self):
        other_user = User.objects.create_user(
            username="anothercustomer",
            email="another@example.com",
            password="Strong-Test-Password-123!"
        )

        other_booking = Booking.objects.create(
            user=other_user,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-02-10",
            check_out="2030-02-11",
            guests=1,
            status="awaiting_payment",
            hold_expires_at=self.booking.hold_expires_at,
            total_amount=Decimal("2000.00"),
            advance_amount=Decimal("1000.00"),
            balance_amount=Decimal("1000.00"),
        )

        response = self.client.post(
            "/api/payments/create-order/",
            {"booking_id": other_booking.id},
            format="json"
        )

        self.assertEqual(response.status_code, 404)


    def test_late_capture_confirmation_does_not_reverse_full_refund(self):
        payment = self.make_payment(status="refunded")
        payment.provider_payment_id = "pay_test_123"
        payment.save(update_fields=["provider_payment_id"])

        self.booking.status = "confirmed"
        self.booking.save(update_fields=["status"])

        result = confirm_captured_payment(
            payment,
            self.captured_provider_data(),
        )

        payment.refresh_from_db()
        self.assertEqual(result.status, "refunded")
        self.assertEqual(payment.status, "refunded")
        self.assertEqual(self.booking.status, "confirmed")

    @override_settings(
        RAZORPAY_KONKAN_LIVE_ENABLED=True,
        RAZORPAY_KONKAN_LIVE_KEY_ID="rzp_live_konkan_testfixture",
        RAZORPAY_KONKAN_LIVE_KEY_SECRET="live-secret-placeholder",
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_konkan_testfixture",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="test-secret-placeholder",
    )
    def test_live_credentials_are_restricted_to_konkan_kinara(self):
        from .payment_utils import (
            PaymentConfigurationError,
            get_checkout_provider_mode,
            get_razorpay_credentials,
        )

        self.hotel.slug = "konkan-kinara-shiroda"
        self.hotel.save(update_fields=["slug"])
        self.assertEqual(get_checkout_provider_mode(booking=self.booking), "live")

        live_payment = self.make_payment()
        live_payment.provider_mode = "live"
        live_payment.save(update_fields=["provider_mode"])
        self.assertEqual(
            get_razorpay_credentials(live_payment)[0],
            "rzp_live_konkan_testfixture",
        )

        self.hotel.slug = "rajgad-resort"
        self.hotel.save(update_fields=["slug"])
        live_payment.refresh_from_db()
        self.assertEqual(get_checkout_provider_mode(booking=self.booking), "test")
        with self.assertRaises(PaymentConfigurationError):
            get_razorpay_credentials(live_payment)

    @override_settings(
        RAZORPAY_KONKAN_LIVE_ENABLED=True,
        RAZORPAY_KONKAN_LIVE_KEY_ID="rzp_live_konkan_fixture",
        RAZORPAY_KONKAN_LIVE_KEY_SECRET="konkan-live-secret",
        RAZORPAY_RAJGAD_LIVE_ENABLED=True,
        RAZORPAY_RAJGAD_LIVE_KEY_ID="rzp_live_rajgad_fixture",
        RAZORPAY_RAJGAD_LIVE_KEY_SECRET="rajgad-live-secret",
    )
    def test_each_hotel_uses_its_own_live_merchant_credentials(self):
        from .payment_utils import (
            get_checkout_provider_account,
            get_checkout_provider_mode,
            get_razorpay_credentials,
        )

        self.hotel.slug = "konkan-kinara-shiroda"
        self.hotel.save(update_fields=["slug"])
        self.assertEqual(get_checkout_provider_account(booking=self.booking), "konkan")
        self.assertEqual(get_checkout_provider_mode(booking=self.booking), "live")
        konkan_payment = self.make_payment()
        konkan_payment.provider_mode = "live"
        konkan_payment.save(update_fields=["provider_mode"])
        self.assertEqual(get_razorpay_credentials(konkan_payment)[0], "rzp_live_konkan_fixture")

        self.hotel.slug = "rajgad-resort"
        self.hotel.save(update_fields=["slug"])
        rajgad_payment = Payment.objects.create(
            booking=self.booking, user=self.user,
            provider_order_id="order_rajgad_live_fixture",
            amount=Decimal("6000.00"), currency="INR",
            provider_account="rajgad", provider_mode="live",
        )
        self.assertEqual(get_checkout_provider_account(booking=self.booking), "rajgad")
        self.assertEqual(get_checkout_provider_mode(booking=self.booking), "live")
        self.assertEqual(get_razorpay_credentials(rajgad_payment)[0], "rzp_live_rajgad_fixture")

    @override_settings(
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_legacy_konkan",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="legacy-konkan-test-secret",
    )
    def test_existing_rajgad_test_payment_keeps_legacy_merchant(self):
        from .payment_utils import get_razorpay_credentials

        self.hotel.slug = "rajgad-resort"
        self.hotel.save(update_fields=["slug"])
        legacy_payment = self.make_payment()
        self.assertEqual(legacy_payment.provider_account, "konkan")
        self.assertEqual(
            get_razorpay_credentials(legacy_payment)[0],
            "rzp_test_legacy_konkan",
        )

    @override_settings(
        RAZORPAY_TEST_MODE=True,
        RAZORPAY_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_TEST_KEY_SECRET="test_secret",
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="test_secret",
    )
    def test_checkout_signature_validates(self):
        from .payment_utils import verify_checkout_signature

        message = b"order_test_123|pay_test_123"

        signature = hmac.new(
            b"test_secret",
            message,
            hashlib.sha256
        ).hexdigest()

        self.assertTrue(
            verify_checkout_signature(
                "order_test_123",
                "pay_test_123",
                signature
            )
        )

        self.assertFalse(
            verify_checkout_signature(
                "order_test_123",
                "pay_test_123",
                "invalid-signature"
            )
        )

    def test_pending_booking_cannot_start_payment(self):
        self.booking.status = "pending"
        self.booking.save(update_fields=["status"])

        response = self.client.post(
            "/api/payments/create-order/",
            {"booking_id": self.booking.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    @override_settings(
        RAZORPAY_TEST_MODE=True,
        RAZORPAY_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_TEST_KEY_SECRET="test_secret",
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="test_secret",
    )
    @patch("apps.bookings.payment_views.fetch_provider_payment")
    def test_valid_payment_verification_confirms_booking(self, mock_fetch):
        payment = self.make_payment()

        message = b"order_test_123|pay_test_123"
        signature = hmac.new(
            b"test_secret",
            message,
            hashlib.sha256
        ).hexdigest()

        mock_fetch.return_value = self.captured_provider_data()

        response = self.client.post(
            "/api/payments/verify/",
            {
                "payment_record_id": payment.id,
                "razorpay_order_id": "order_test_123",
                "razorpay_payment_id": "pay_test_123",
                "razorpay_signature": signature,
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["verified"])

        self.booking.refresh_from_db()
        payment.refresh_from_db()

        self.assertEqual(self.booking.status, "confirmed")
        self.assertEqual(payment.status, "captured")

    @override_settings(
        RAZORPAY_TEST_MODE=True,
        RAZORPAY_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_TEST_KEY_SECRET="test_secret",
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="test_secret",
    )
    @patch("apps.bookings.payment_views.fetch_provider_payment")
    def test_wrong_amount_does_not_confirm_booking(self, mock_fetch):
        payment = self.make_payment()

        message = b"order_test_123|pay_test_123"
        signature = hmac.new(
            b"test_secret",
            message,
            hashlib.sha256
        ).hexdigest()

        provider_data = self.captured_provider_data()
        provider_data["amount"] = 100

        mock_fetch.return_value = provider_data

        response = self.client.post(
            "/api/payments/verify/",
            {
                "payment_record_id": payment.id,
                "razorpay_order_id": "order_test_123",
                "razorpay_payment_id": "pay_test_123",
                "razorpay_signature": signature,
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["verified"])
        self.assertEqual(response.data["status"], "amount_mismatch_review")
        self.assertIn("booking is not confirmed", response.data["detail"].lower())

        self.booking.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(self.booking.status, "awaiting_payment")
        self.assertEqual(payment.status, "amount_mismatch_review")
        self.assertEqual(payment.amount, Decimal("6000.00"))
        self.assertEqual(payment.captured_amount, Decimal("1.00"))
        self.assertEqual(payment.captured_currency, "INR")
        self.assertEqual(payment.provider_payment_id, "pay_test_123")
        self.assertFalse(hasattr(payment, "digital_receipt"))
        self.assertEqual(
            Notification.objects.filter(
                booking=self.booking,
                notification_type="payment_review",
            ).count(),
            2,
        )

        retry_order = self.client.post(
            "/api/payments/create-order/",
            {"booking_id": self.booking.id},
            format="json",
        )
        self.assertEqual(retry_order.status_code, 409)
        self.assertIn("Do not create another payment", retry_order.data["detail"])

        # A repeated verification is idempotent and does not duplicate alerts.
        confirm_captured_payment(payment, provider_data)
        self.assertEqual(
            Notification.objects.filter(
                booking=self.booking,
                notification_type="payment_review",
            ).count(),
            2,
        )

    @override_settings(
        RAZORPAY_TEST_MODE=True,
        RAZORPAY_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_TEST_KEY_SECRET="test_secret",
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="test_secret",
    )
    @patch("apps.bookings.payment_views.fetch_provider_payment")
    def test_expired_hold_payment_requires_review(self, mock_fetch):
        payment = self.make_payment()

        self.booking.hold_expires_at = timezone.now() - timedelta(minutes=1)
        self.booking.save(update_fields=["hold_expires_at"])

        message = b"order_test_123|pay_test_123"
        signature = hmac.new(
            b"test_secret",
            message,
            hashlib.sha256
        ).hexdigest()

        mock_fetch.return_value = self.captured_provider_data()

        response = self.client.post(
            "/api/payments/verify/",
            {
                "payment_record_id": payment.id,
                "razorpay_order_id": "order_test_123",
                "razorpay_payment_id": "pay_test_123",
                "razorpay_signature": signature,
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "late_paid_review")

        self.booking.refresh_from_db()
        payment.refresh_from_db()

        self.assertEqual(self.booking.status, "awaiting_payment")
        self.assertEqual(payment.status, "late_paid_review")

    @override_settings(
        RAZORPAY_TEST_MODE=True,
        RAZORPAY_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_TEST_KEY_SECRET="test_secret",
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="test_secret",
        RAZORPAY_TEST_WEBHOOK_SECRET="webhook_secret",
        RAZORPAY_KONKAN_TEST_WEBHOOK_SECRET="webhook_secret",
    )
    @patch("apps.bookings.payment_views.fetch_provider_payment")
    def test_webhook_captures_payment_and_duplicate_is_idempotent(
        self,
        mock_fetch
    ):
        payment = self.make_payment()

        mock_fetch.return_value = self.captured_provider_data()

        payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test_123",
                        "order_id": "order_test_123",
                    }
                }
            }
        }

        body = json.dumps(payload).encode("utf-8")

        signature = hmac.new(
            b"webhook_secret",
            body,
            hashlib.sha256
        ).hexdigest()

        headers = {
            "HTTP_X_RAZORPAY_SIGNATURE": signature,
            "HTTP_X_RAZORPAY_EVENT_ID": "event_test_123",
            "content_type": "application/json",
        }

        first = self.client.post(
            "/api/payments/webhook/",
            data=body,
            **headers
        )

        second = self.client.post(
            "/api/payments/webhook/",
            data=body,
            **headers
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(mock_fetch.call_count, 1)

        payment.refresh_from_db()
        self.booking.refresh_from_db()

        self.assertEqual(payment.status, "captured")
        self.assertEqual(self.booking.status, "confirmed")
        self.assertTrue(
            PaymentWebhookEvent.objects.get(
                provider_event_id="event_test_123"
            ).processed
        )

    @override_settings(
        RAZORPAY_TEST_MODE=True,
        RAZORPAY_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_TEST_KEY_SECRET="test_secret",
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="test_secret",
        RAZORPAY_TEST_WEBHOOK_SECRET="webhook_secret",
        RAZORPAY_KONKAN_TEST_WEBHOOK_SECRET="webhook_secret",
    )
    @patch("apps.bookings.payment_views.fetch_provider_payment")
    def test_webhook_records_amount_mismatch_and_acknowledges_event(self, mock_fetch):
        payment = self.make_payment()
        provider_data = self.captured_provider_data()
        provider_data["amount"] = 100
        mock_fetch.return_value = provider_data

        payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test_123",
                        "order_id": "order_test_123",
                    }
                }
            }
        }
        body = json.dumps(payload).encode("utf-8")
        signature = hmac.new(
            b"webhook_secret", body, hashlib.sha256
        ).hexdigest()
        headers = {
            "HTTP_X_RAZORPAY_SIGNATURE": signature,
            "HTTP_X_RAZORPAY_EVENT_ID": "event_amount_mismatch_123",
            "content_type": "application/json",
        }

        first = self.client.post("/api/payments/webhook/", data=body, **headers)
        second = self.client.post("/api/payments/webhook/", data=body, **headers)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(mock_fetch.call_count, 1)

        payment.refresh_from_db()
        self.booking.refresh_from_db()
        self.assertEqual(payment.status, "amount_mismatch_review")
        self.assertEqual(payment.amount, Decimal("6000.00"))
        self.assertEqual(payment.captured_amount, Decimal("1.00"))
        self.assertEqual(self.booking.status, "awaiting_payment")
        self.assertTrue(
            PaymentWebhookEvent.objects.get(
                provider_event_id="event_amount_mismatch_123"
            ).processed
        )

    @override_settings(
        RAZORPAY_TEST_WEBHOOK_SECRET="webhook_secret",
        RAZORPAY_KONKAN_TEST_WEBHOOK_SECRET="webhook_secret",
    )
    def test_webhook_rejects_invalid_signature(self):
        body = json.dumps({
            "event": "payment.captured",
            "payload": {},
        }).encode("utf-8")

        response = self.client.post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE="invalid",
            HTTP_X_RAZORPAY_EVENT_ID="event_invalid",
        )

        self.assertEqual(response.status_code, 400)


    @override_settings(
        RAZORPAY_TEST_MODE=True,
        RAZORPAY_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_TEST_KEY_SECRET="test_secret",
        RAZORPAY_KONKAN_TEST_KEY_ID="rzp_test_example",
        RAZORPAY_KONKAN_TEST_KEY_SECRET="test_secret",
    )
    @patch("apps.bookings.payment_views.fetch_provider_payment")
    def test_payment_captured_after_booking_cancelled_requires_review(
        self,
        mock_fetch
    ):
        payment = self.make_payment()

        self.client.force_authenticate(self.owner)

        cancellation_response = self.client.post(
            f"/api/bookings/{self.booking.id}/cancel/"
        )

        self.assertEqual(cancellation_response.status_code, 200)

        self.booking.refresh_from_db()
        payment.refresh_from_db()

        self.assertEqual(self.booking.status, "cancelled")
        self.assertIsNone(self.booking.hold_expires_at)
        self.assertEqual(payment.status, "created")

        self.client.force_authenticate(self.user)

        message = b"order_test_123|pay_test_123"
        signature = hmac.new(
            b"test_secret",
            message,
            hashlib.sha256
        ).hexdigest()

        mock_fetch.return_value = self.captured_provider_data()

        response = self.client.post(
            "/api/payments/verify/",
            {
                "payment_record_id": payment.id,
                "razorpay_order_id": "order_test_123",
                "razorpay_payment_id": "pay_test_123",
                "razorpay_signature": signature,
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "late_paid_review")

        self.booking.refresh_from_db()
        payment.refresh_from_db()

        self.assertEqual(self.booking.status, "cancelled")
        self.assertEqual(payment.status, "late_paid_review")
