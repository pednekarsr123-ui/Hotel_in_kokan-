import hashlib
import hmac
import json

from decimal import Decimal
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room

from .models import Booking, Notification, Payment, PaymentWebhookEvent, RefundRequest


@override_settings(
    RAZORPAY_TEST_WEBHOOK_SECRET="refund-webhook-test-secret",
    RAZORPAY_KONKAN_TEST_WEBHOOK_SECRET="refund-webhook-test-secret",
)
class RefundWebhookTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="refund_webhook_customer",
            email="refund_webhook_customer@example.com",
            password="Test-Password-123!",
        )
        self.owner = User.objects.create_user(
            username="refund_webhook_owner",
            email="refund_webhook_owner@example.com",
            password="Test-Password-123!",
        )
        self.hotel = Hotel.objects.create(
            name="Refund Webhook Hotel",
            slug="konkan-kinara-shiroda",
            location="Konkan",
            description="Refund webhook test hotel.",
            owner=self.owner,
        )
        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Webhook Room",
            price_per_night="1500.00",
            max_guests=2,
            total_rooms=2,
        )
        self.booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in=(timezone.localdate() + timedelta(days=30)),
            check_out=(timezone.localdate() + timedelta(days=31)),
            guests=1,
            status="confirmed",
            total_amount=Decimal("1000.00"),
            advance_amount=Decimal("1000.00"),
            balance_amount=Decimal("0.00"),
        )
        self.payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            provider_payment_id="pay_refund_webhook_123",
            provider_order_id="order_refund_webhook_123",
            amount=Decimal("1000.00"),
            currency="INR",
            status="captured",
        )
        self.refund = RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("1000.00"),
            reason="Refund webhook integration test.",
            status="approved",
            provider_refund_id="rfnd_refund_webhook_123",
        )
        self.client = APIClient()

    def post_event(self, event_type, provider_status, event_id):
        payload = {
            "event": event_type,
            "payload": {
                "refund": {
                    "entity": {
                        "id": self.refund.provider_refund_id,
                        "payment_id": self.payment.provider_payment_id,
                        "amount": 100000,
                        "currency": "INR",
                        "status": provider_status,
                        "notes": {"refund_request_id": str(self.refund.pk)},
                    }
                }
            },
        }
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        signature = hmac.new(
            b"refund-webhook-test-secret",
            body,
            hashlib.sha256,
        ).hexdigest()
        return self.client.post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=signature,
            HTTP_X_RAZORPAY_EVENT_ID=event_id,
        )

    def test_refund_created_event_sets_processing_and_notifies_customer(self):
        response = self.post_event("refund.created", "pending", "refund-created-1")
        self.assertEqual(response.status_code, 200)
        self.refund.refresh_from_db()
        self.assertEqual(self.refund.status, "processing")
        self.assertTrue(Notification.objects.filter(
            recipient=self.customer,
            booking=self.booking,
            notification_type="refund_processing",
        ).exists())

    def test_refund_created_event_accepts_already_processed_provider_status(self):
        # Razorpay's official refund.created sample payload can already
        # contain status="processed"; use the entity state as authoritative.
        response = self.post_event(
            "refund.created",
            "processed",
            "refund-created-processed-1",
        )
        self.assertEqual(response.status_code, 200)
        self.refund.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.refund.status, "succeeded")
        self.assertEqual(self.payment.status, "refunded")
        notification = Notification.objects.get(
            recipient=self.customer,
            notification_type="refund_succeeded",
        )
        self.assertEqual(notification.title, "Refund processed")
        self.assertEqual(
            notification.message,
            "Amount will be credited to your bank account within 5–7 working days "
            "after the refund has processed.",
        )

    def test_refund_processed_event_marks_full_payment_refunded(self):
        self.refund.status = "processing"
        self.refund.save(update_fields=["status"])
        response = self.post_event("refund.processed", "processed", "refund-processed-1")
        self.assertEqual(response.status_code, 200)
        self.refund.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.refund.status, "succeeded")
        self.assertEqual(self.payment.status, "refunded")
        notification = Notification.objects.get(
            recipient=self.customer,
            notification_type="refund_succeeded",
        )
        self.assertEqual(notification.title, "Refund processed")
        self.assertEqual(
            notification.message,
            "Amount will be credited to your bank account within 5–7 working days "
            "after the refund has processed.",
        )

    def test_refund_failed_event_marks_failed_without_marking_payment_refunded(self):
        self.refund.status = "processing"
        self.refund.save(update_fields=["status"])
        response = self.post_event("refund.failed", "failed", "refund-failed-1")
        self.assertEqual(response.status_code, 200)
        self.refund.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.refund.status, "failed")
        self.assertEqual(self.payment.status, "captured")

    def test_duplicate_refund_webhook_is_idempotent(self):
        first = self.post_event("refund.created", "pending", "refund-duplicate-1")
        second = self.post_event("refund.created", "pending", "refund-duplicate-1")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(
            PaymentWebhookEvent.objects.filter(
                provider_event_id="refund-duplicate-1"
            ).count(),
            1,
        )
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.customer,
                notification_type="refund_processing",
            ).count(),
            1,
        )

    def test_invalid_refund_webhook_signature_is_rejected(self):
        body = json.dumps({"event": "refund.processed"}).encode("utf-8")
        response = self.client.post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE="invalid",
            HTTP_X_RAZORPAY_EVENT_ID="refund-invalid-1",
        )
        self.assertEqual(response.status_code, 400)
