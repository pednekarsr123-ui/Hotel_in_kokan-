from decimal import Decimal
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.hotels.models import Hotel, Room

from .models import Booking, Payment, RefundRequest


class RefundRequestAPITests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="refund_customer",
            email="refund_customer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.owner = User.objects.create_user(
            username="refund_owner",
            email="refund_owner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.other_customer = User.objects.create_user(
            username="refund_other_customer",
            email="refund_other_customer@example.com",
            password="Strong-Test-Password-123!"
        )

        self.other_owner = User.objects.create_user(
            username="refund_other_owner",
            email="refund_other_owner@example.com",
            password="Strong-Test-Password-123!"
        )

        self.hotel = Hotel.objects.create(
            name="Refund Test Hotel",
            location="Konkan",
            owner=self.owner
        )

        self.room = Room.objects.create(
            hotel=self.hotel,
            name="Refund Test Room",
            price_per_night=Decimal("2000.00"),
            max_guests=2,
            total_rooms=3,
            is_active=True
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
            provider_order_id="refund_order_123",
            provider_payment_id="refund_payment_123",
            amount=Decimal("6000.00"),
            currency="INR",
            receipt="refund-test-receipt",
            status="captured",
        )

        self.client = APIClient()
        self.client.force_authenticate(self.customer)

        self.url = "/api/payments/refunds/"

    def request_refund(self, payment_id=None, amount="1000.00", reason=None):
        return self.client.post(
            self.url,
            {
                "payment_id": payment_id or self.payment.id,
                "amount": amount,
                "reason": reason or "Requesting refund for my booking.",
            },
            format="json"
        )

    def test_customer_can_request_refund_for_captured_payment(self):
        response = self.request_refund()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["refund"]["status"], "pending")
        self.assertEqual(
            Decimal(response.data["refund"]["amount"]),
            Decimal("1000.00")
        )

        refund = RefundRequest.objects.get()
        self.assertEqual(refund.payment, self.payment)
        self.assertEqual(refund.requester, self.customer)
        self.assertEqual(refund.status, "pending")

    def test_customer_cannot_request_refund_for_another_users_payment(self):
        other_booking = Booking.objects.create(
            user=self.other_customer,
            hotel=self.hotel,
            room=self.room,
            check_in="2030-02-10",
            check_out="2030-02-11",
            guests=1,
            room_count=1,
            total_amount=Decimal("2000.00"),
            advance_amount=Decimal("1000.00"),
            balance_amount=Decimal("1000.00"),
            status="confirmed",
        )

        other_payment = Payment.objects.create(
            booking=other_booking,
            user=self.other_customer,
            provider_order_id="refund_order_other",
            amount=Decimal("1000.00"),
            currency="INR",
            status="captured",
        )

        response = self.request_refund(payment_id=other_payment.id)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_refund_rejected_for_uncaptured_payment(self):
        payment = Payment.objects.create(
            booking=self.booking,
            user=self.customer,
            provider_order_id="refund_order_uncaptured",
            amount=Decimal("6000.00"),
            currency="INR",
            status="created",
        )

        response = self.request_refund(payment_id=payment.id)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_refund_amount_cannot_exceed_payment_amount(self):
        response = self.request_refund(amount="6000.01")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_invalid_refund_amount_is_rejected(self):
        invalid_amounts = [
            "0",
            "-100",
            "invalid",
            "100.999",
        ]

        for amount in invalid_amounts:
            with self.subTest(amount=amount):
                response = self.request_refund(amount=amount)
                self.assertEqual(response.status_code, 400)

        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_refund_amount_below_one_rupee_is_rejected(self):
        response = self.request_refund(amount="0.50")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_short_reason_is_rejected(self):
        response = self.request_refund(reason="Too short")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_pending_refund_reserves_refundable_balance(self):
        first_response = self.request_refund(amount="4000.00")

        self.assertEqual(first_response.status_code, 201)

        second_response = self.request_refund(amount="2500.00")

        self.assertEqual(second_response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 1)

        third_response = self.request_refund(amount="2000.00")

        self.assertEqual(third_response.status_code, 201)
        self.assertEqual(RefundRequest.objects.count(), 2)

    def test_customer_can_see_own_refund_requests(self):
        self.request_refund(amount="1000.00")

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["payment_id"], self.payment.id)

    def test_hotel_owner_can_see_refunds_for_owned_hotel(self):
        RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("1000.00"),
            reason="Testing hotel owner refund visibility.",
            status="pending",
        )

        self.client.force_authenticate(self.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["hotel_name"], self.hotel.name)

    def test_other_hotel_owner_cannot_see_refunds(self):
        RefundRequest.objects.create(
            payment=self.payment,
            requester=self.customer,
            amount=Decimal("1000.00"),
            reason="Testing owner access restrictions.",
            status="pending",
        )

        self.client.force_authenticate(self.other_owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)
