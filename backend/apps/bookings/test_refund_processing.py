
from decimal import Decimal
from datetime import timedelta
from unittest.mock import Mock, patch

import requests

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room

from .models import Booking, Notification, Payment, RefundRequest
from .refund_utils import (
    RefundProcessingError,
    get_refund_amount_paise,
    submit_or_refresh_provider_refund,
)


class RefundProcessingTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="processing_customer",
            email="processing_customer@example.com",
            password="Test-Password-123!",
        )

        self.owner = User.objects.create_user(
            username="processing_owner",
            email="processing_owner@example.com",
            password="Test-Password-123!",
        )

        self.hotel = Hotel.objects.create(
            name="Refund Processing Test Hotel",
            location="Konkan",
            owner=self.owner,
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Refund Processing Test Room",
            price_per_night=Decimal("2000.00"),
            max_guests=2,
            total_rooms=3,
            is_active=True,
        )

        self.booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-01-10",
            check_out="2030-01-13",
            guests=2,
            room_count=2,
            total_amount=Decimal("12000.00"),
            advance_amount=Decimal("6000.00"),
            balance_amount=Decimal("6000.00"),
            status="confirmed",
            hold_expires_at=timezone.now() + timedelta(minutes=30),
        )

        self.payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            provider="razorpay",
            provider_order_id="order_test_refund_123",
            provider_payment_id="pay_test_refund_123",
            amount=Decimal("6000.00"),
            currency="INR",
            status="captured",
        )

        self.refund = RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("1000.00"),
            reason="Testing refund processing safely.",
            status="approved",
            reviewed_by=self.owner,
            reviewed_at=timezone.now(),
        )

    def provider_response(
        self,
        status="pending",
        amount=100000,
        refund_id="rfnd_test_123",
        currency="",
    ):
        return {
            "id": refund_id,
            "entity": "refund",
            "payment_id": self.payment.provider_payment_id,
            "amount": amount,
            "currency": currency,
            "status": status,
        }

    def mocked_http_response(self, data):
        response = Mock()
        response.json.return_value = data
        response.raise_for_status.return_value = None
        return response

    @patch(
        "apps.bookings.refund_utils.get_razorpay_credentials",
        return_value=("rzp_test_example", "test-secret-placeholder"),
    )
    @patch("apps.bookings.refund_utils.requests.post")
    def test_pending_refund_is_recorded_as_processing(
        self,
        mocked_post,
        mocked_credentials,
    ):
        mocked_post.return_value = self.mocked_http_response(
            self.provider_response(status="pending")
        )

        refund = submit_or_refresh_provider_refund(self.refund)

        self.assertEqual(refund.status, "processing")
        self.assertFalse(Notification.objects.filter(
            recipient=self.customer,
            notification_type="refund_succeeded",
        ).exists())
        self.assertEqual(
            refund.provider_refund_id,
            "rfnd_test_123",
        )
        self.assertIsNone(refund.processed_at)

        mocked_post.assert_called_once()

        call_kwargs = mocked_post.call_args.kwargs

        self.assertEqual(
            call_kwargs["headers"]["X-Refund-Idempotency"],
            f"HIK-refund-{self.refund.id}",
        )

        self.assertEqual(
            call_kwargs["json"]["amount"],
            100000,
        )

    @patch(
        "apps.bookings.refund_utils.get_razorpay_credentials",
        return_value=("rzp_test_example", "test-secret-placeholder"),
    )
    @patch("apps.bookings.refund_utils.requests.post")
    def test_successful_partial_refund_is_recorded(
        self,
        mocked_post,
        mocked_credentials,
    ):
        mocked_post.return_value = self.mocked_http_response(
            self.provider_response(status="processed")
        )

        refund = submit_or_refresh_provider_refund(self.refund)

        self.assertEqual(refund.status, "succeeded")
        self.assertIsNotNone(refund.processed_at)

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

        self.payment.refresh_from_db()

        # A partial refund must not mark the entire payment refunded.
        self.assertEqual(self.payment.status, "captured")

    @patch(
        "apps.bookings.refund_utils.get_razorpay_credentials",
        return_value=("rzp_test_example", "test-secret-placeholder"),
    )
    @patch("apps.bookings.refund_utils.requests.post")
    def test_successful_full_refund_updates_payment_status(
        self,
        mocked_post,
        mocked_credentials,
    ):
        self.refund.amount = self.payment.amount
        self.refund.save(update_fields=["amount"])

        mocked_post.return_value = self.mocked_http_response(
            self.provider_response(
                status="processed",
                amount=600000,
            )
        )

        refund = submit_or_refresh_provider_refund(self.refund)

        self.assertEqual(refund.status, "succeeded")

        self.payment.refresh_from_db()

        self.assertEqual(self.payment.status, "refunded")

    @patch(
        "apps.bookings.refund_utils.get_razorpay_credentials",
        return_value=("rzp_test_example", "test-secret-placeholder"),
    )
    @patch("apps.bookings.refund_utils.requests.post")
    def test_failed_refund_is_recorded(
        self,
        mocked_post,
        mocked_credentials,
    ):
        mocked_post.return_value = self.mocked_http_response(
            self.provider_response(status="failed")
        )

        refund = submit_or_refresh_provider_refund(self.refund)

        self.assertEqual(refund.status, "failed")
        self.assertIsNotNone(refund.processed_at)
        self.assertEqual(
            refund.provider_refund_id,
            "rfnd_test_123",
        )

        self.payment.refresh_from_db()

        self.assertEqual(self.payment.status, "captured")

    @patch(
        "apps.bookings.refund_utils.fetch_provider_refund"
    )
    @patch(
        "apps.bookings.refund_utils.create_provider_refund"
    )
    def test_existing_provider_refund_is_fetched_not_recreated(
        self,
        mocked_create,
        mocked_fetch,
    ):
        self.refund.status = "processing"
        self.refund.provider_refund_id = "rfnd_test_existing"
        self.refund.save(
            update_fields=["status", "provider_refund_id"]
        )

        mocked_fetch.return_value = self.provider_response(
            status="processed",
            refund_id="rfnd_test_existing",
        )

        refund = submit_or_refresh_provider_refund(self.refund)

        self.assertEqual(refund.status, "succeeded")

        mocked_fetch.assert_called_once_with(
            "rfnd_test_existing",
            self.payment
        )
        mocked_create.assert_not_called()

    @patch(
        "apps.bookings.refund_utils.get_razorpay_credentials",
        return_value=("rzp_test_example", "test-secret-placeholder"),
    )
    @patch("apps.bookings.refund_utils.requests.post")
    def test_retry_after_network_timeout_reuses_same_idempotency_key(
        self,
        mocked_post,
        mocked_credentials,
    ):
        mocked_post.side_effect = [
            requests.Timeout("Simulated network timeout"),
            self.mocked_http_response(
                self.provider_response(status="pending")
            ),
        ]

        with self.assertRaises(requests.Timeout):
            submit_or_refresh_provider_refund(self.refund)

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "approved")
        self.assertIsNone(self.refund.provider_refund_id)

        refund = submit_or_refresh_provider_refund(self.refund)

        self.assertEqual(refund.status, "processing")
        self.assertEqual(mocked_post.call_count, 2)

        first_call = mocked_post.call_args_list[0]
        second_call = mocked_post.call_args_list[1]

        self.assertEqual(
            first_call.kwargs["headers"]["X-Refund-Idempotency"],
            second_call.kwargs["headers"]["X-Refund-Idempotency"],
        )

        self.assertEqual(
            first_call.kwargs["json"],
            second_call.kwargs["json"],
        )

    def test_refund_below_one_rupee_is_rejected(self):
        with self.assertRaises(RefundProcessingError):
            get_refund_amount_paise(Decimal("0.50"))

        self.assertEqual(
            get_refund_amount_paise(Decimal("1.00")),
            100,
        )

    @patch(
        "apps.bookings.refund_utils.get_razorpay_credentials",
        return_value=("rzp_test_example", "test-secret-placeholder"),
    )
    @patch("apps.bookings.refund_utils.requests.post")
    def test_wrong_provider_payment_id_is_rejected(
        self,
        mocked_post,
        mocked_credentials,
    ):
        mocked_post.return_value = self.mocked_http_response({
            **self.provider_response(status="pending"),
            "payment_id": "pay_wrong_payment",
        })

        with self.assertRaises(RefundProcessingError):
            submit_or_refresh_provider_refund(self.refund)

        self.refund.refresh_from_db()

        self.assertEqual(self.refund.status, "approved")
        self.assertIsNone(self.refund.provider_refund_id)
