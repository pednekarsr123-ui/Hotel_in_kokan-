from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.hotels.models import Hotel
from .models import Booking, Payment, RefundRequest


User = get_user_model()


class OwnerRefundWorkflowTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="refundhotelowner",
            email="refundowner@example.com",
            password="TestPassword123!",
        )
        self.other_owner = User.objects.create_user(
            username="otherrefundowner",
            email="otherrefundowner@example.com",
            password="TestPassword123!",
        )
        self.customer = User.objects.create_user(
            username="refundcustomer",
            email="refundcustomer@example.com",
            password="TestPassword123!",
        )

        self.hotel = Hotel.objects.create(
            name="Refund Workflow Hotel",
            slug="refund-workflow-hotel",
            location="Test Location",
            description="Hotel used for owner refund workflow tests.",
            owner=self.owner,
        )

        check_in = date.today() + timedelta(days=20)
        booking = Booking.objects.create(
            user=self.customer,
            hotel=self.hotel,
            check_in=check_in,
            check_out=check_in + timedelta(days=2),
            guests=1,
            status="confirmed",
        )

        payment = Payment.objects.create(
            booking=booking,
            user=self.customer,
            provider="razorpay",
            provider_payment_id="pay_refund_workflow_test_001",
            amount="1000.00",
            currency="INR",
            status="captured",
        )

        self.refund = RefundRequest.objects.create(
            payment=payment,
            requester=self.customer,
            amount="500.00",
            reason="Guest requested a refund for a schedule change.",
        )

        self.client.force_authenticate(user=self.owner)

    def review_url(self):
        return f"/api/payments/refunds/{self.refund.pk}/review/"

    def process_url(self):
        return f"/api/payments/refunds/{self.refund.pk}/process/"

    def test_hotel_owner_can_approve_pending_refund(self):
        response = self.client.post(
            self.review_url(),
            {"action": "approve"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.refund.refresh_from_db()
        self.assertEqual(self.refund.status, "approved")
        self.assertEqual(self.refund.reviewed_by, self.owner)
        self.assertIsNotNone(self.refund.reviewed_at)

    def test_hotel_owner_can_reject_pending_refund(self):
        response = self.client.post(
            self.review_url(),
            {"action": "reject", "review_notes": "Please contact support."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.refund.refresh_from_db()
        self.assertEqual(self.refund.status, "rejected")
        self.assertEqual(self.refund.reviewed_by, self.owner)

    def test_unrelated_owner_cannot_review_refund(self):
        self.client.force_authenticate(user=self.other_owner)

        response = self.client.post(
            self.review_url(),
            {"action": "approve"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.refund.refresh_from_db()
        self.assertEqual(self.refund.status, "pending")

    def test_non_pending_refund_cannot_be_reviewed_again(self):
        self.refund.status = "approved"
        self.refund.save(update_fields=["status"])

        response = self.client.post(
            self.review_url(),
            {"action": "reject"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    @patch("apps.bookings.refund_views.submit_or_refresh_provider_refund")
    def test_live_mode_refund_processing_uses_original_payment_utility(self, submit):
        self.refund.payment.provider_mode = "live"
        self.refund.payment.save(update_fields=["provider_mode"])
        self.refund.status = "approved"
        self.refund.save(update_fields=["status"])

        result = self.refund
        result.status = "processing"
        result.provider_refund_id = "rfnd_mock_live_001"
        submit.return_value = result

        response = self.client.post(self.process_url(), {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "processing")
        submit.assert_called_once_with(self.refund)

    @patch("apps.bookings.refund_views.submit_or_refresh_provider_refund")
    def test_test_mode_processing_uses_refund_utility(self, submit):
        self.refund.status = "approved"
        self.refund.save(update_fields=["status"])

        result = self.refund
        result.status = "processing"
        result.provider_refund_id = "rfnd_mock_test_001"
        submit.return_value = result

        response = self.client.post(self.process_url(), {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "processing")
        submit.assert_called_once_with(self.refund)
